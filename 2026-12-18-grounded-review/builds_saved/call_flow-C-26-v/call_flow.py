"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` simulates the agent's call logic against the log and
returns what the agent did and how the call ended; ``summary(result)`` renders
that result as a fixed-layout text report.  Standard library only.
"""

import json
import math

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#ABCD"

FILLERS = {
    "uh", "um", "uhm", "umm", "uhh", "er", "erm", "ah", "hmm", "hm", "mm",
    "mhm", "huh", "ok", "okay", "k",
}
NUM_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
BILLING_WORDS = {"billing", "bill", "bills", "payment", "payments", "pay", "invoice"}
HOURS_WORDS = {"hours", "hour", "open", "opening"}
AGENT_WORDS = {"agent", "representative", "rep", "human", "person", "operator", "someone"}
DIGIT_CHOICES = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
NO_WORDS = {"no", "nope", "nothing", "bye", "goodbye", "done"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
# Words that negate a menu keyword when they appear just before it ("don't want to cancel").
NEGATORS = {"not", "dont", "never", "doesnt", "without", "wont", "isnt"}
NEG_WINDOW = 3
# Carrier words allowed around a spoken menu number ("press two", "option 1 please").
CHOICE_CARRIERS = {"press", "pressing", "option", "number", "key", "please", "the", "i",
                   "choose", "pick", "select", "want", "id", "like", "its", "for"}

INPUT_STEPS = ("verify", "menu", "anything_else")
WRONG_PIN_LIMIT = 3


def _finite(x):
    """True for a finite real number; huge ints that overflow a float are not."""
    try:
        return math.isfinite(x)
    except (OverflowError, TypeError, ValueError):
        return False


def _r(x):
    return round(float(x), 9)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _tokens(text):
    out = []
    for ch in text.lower().replace("'", "").replace("\u2019", ""):
        out.append(ch if ch.isalnum() else " ")
    return "".join(out).split()


def _digits(tokens):
    ds = ""
    for tok in tokens:
        if tok.isdigit():
            ds += tok
        elif tok in NUM_WORDS:
            ds += NUM_WORDS[tok]
    return ds


def _keyword(tok):
    if tok in BILLING_WORDS:
        return "billing"
    if tok.startswith("cancel"):
        return "cancel"
    if tok in HOURS_WORDS:
        return "hours"
    if tok in AGENT_WORDS:
        return "agent"
    return None


def _menu_intent(tokens):
    """Menu choice from speech: keywords first (skipping negated ones), then a bare
    spoken key number ("two", "press 1"). Number words inside ordinary sentences
    ("I have two questions") are not keys."""
    for i, tok in enumerate(tokens):
        intent = _keyword(tok)
        if intent is None:
            continue
        if any(w in NEGATORS for w in tokens[max(0, i - NEG_WINDOW):i]):
            continue
        return intent
    rest = [tok for tok in tokens if tok not in CHOICE_CARRIERS and tok not in FILLERS]
    if len(rest) == 1:
        d = NUM_WORDS.get(rest[0], rest[0])
        if d in DIGIT_CHOICES:
            return DIGIT_CHOICES[d]
    return None


def _is_no(tokens):
    if any(t in NO_WORDS for t in tokens):
        return True
    joined = " ".join(tokens)
    return "thats all" in joined or "that is all" in joined


def _is_yes(tokens):
    return any(t in YES_WORDS for t in tokens)


def _validate(raw):
    """Return (event, None) or (None, error_code) for one non-blank line."""
    try:
        ev = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None, "bad_json"
    if not isinstance(ev, dict):
        return None, "bad_json"
    t = ev.get("t")
    if not _is_num(t) or not _finite(t) or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return None, "bad_type"
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS or not isinstance(ev.get("result"), str):
            return None, "bad_field"
    elif typ == "user":
        if not isinstance(ev.get("text"), str):
            return None, "bad_field"
        conf = ev.get("conf")
        if conf is not None and (not _is_num(conf) or not _finite(conf)
                                 or conf < 0 or conf > 1):
            return None, "bad_field"
    elif typ == "dtmf":
        d = ev.get("digit")
        if _is_num(d) and isinstance(d, int) and 0 <= d <= 9:
            d = ev["digit"] = str(d)
        if isinstance(d, str) and len(d) == 1:
            d = ev["digit"] = d.upper()
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return None, "bad_field"
    elif typ == "transfer":
        s = ev.get("status")
        if not isinstance(s, str) or s not in TRANSFER_STATUSES:
            return None, "bad_field"
    return ev, None


class _Sim:
    def __init__(self, p):
        self.p = p
        self.actions = []
        self.steps = []
        self.interrupts = []
        self.retries = 0
        self.outcome = None
        self.ended_at = None
        self.hung_up_by = None
        self.amd = None
        self.verified = False
        self.transferred_to = None

        self.connected = False
        self.done = False
        self.step = None
        self.step_retries = 0
        self.wrong_pins = 0
        self.dtmf_buf = ""

        self.prompt = None
        self.prompt_end = None
        self.after_prompt = None      # "input" | "transfer" | "hangup"
        self.closing_outcome = None   # outcome fixed once a closing prompt starts
        self.input_deadline = None
        self.amd_deadline = None
        self.beep_deadline = None
        self.next_queue = None
        self.transfer_queue = None
        self.transfer_deadline = None
        self.transfer_pending = False
        self.tried_fallback = False

    # ---- helpers -------------------------------------------------------
    def set_step(self, name):
        if self.step != name:
            self.steps.append(name)
            self.step = name
            self.step_retries = 0

    def say(self, t, prompt, after):
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = _r(t + self.p["prompt_len"])
        self.after_prompt = after
        self.input_deadline = None

    def finish(self, outcome, t, by):
        self.done = True
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.prompt = None
        self.input_deadline = None
        self.amd_deadline = None
        self.beep_deadline = None
        self.transfer_pending = False

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(outcome, t, "agent")

    # ---- timers --------------------------------------------------------
    def next_timer(self):
        """(time, kind, agent_owned) of the next timer, or None."""
        if self.done:
            return None
        if self.prompt is not None:
            return self.prompt_end, "prompt_end", True
        if self.step == "detect" and self.amd_deadline is not None:
            return self.amd_deadline, "amd_timeout", False
        if self.beep_deadline is not None:
            return self.beep_deadline, "beep_timeout", False
        if self.input_deadline is not None:
            return self.input_deadline, "no_input", False
        if self.transfer_pending:
            return self.transfer_deadline, "transfer_timeout", False
        return None

    def advance(self, t):
        """Fire timers due before an event at t (agent actions win ties)."""
        t = _r(t)
        while True:
            nxt = self.next_timer()
            if nxt is None:
                return
            when, kind, agent = nxt
            if when < t or (agent and when == t):
                self.fire(kind, when)
            else:
                return

    def fire(self, kind, when):
        if kind == "prompt_end":
            after = self.after_prompt
            self.prompt = None
            self.after_prompt = None
            if after == "input":
                self.input_deadline = _r(when + self.p["no_input"])
            elif after == "transfer":
                self.do_transfer(when, self.next_queue)
            elif after == "hangup":
                self.agent_hangup(when, self.closing_outcome)
        elif kind == "amd_timeout":
            self.amd_deadline = None
            self.amd = "unknown"
            self.start_verify(when)
        elif kind == "beep_timeout":
            self.start_voicemail(when)
        elif kind == "no_input":
            self.input_deadline = None
            if self.step == "verify" and self.dtmf_buf:
                # A partial PIN followed by silence is a (wrong) PIN attempt.
                self.check_pin(when, self.dtmf_buf)
            else:
                self.dtmf_buf = ""
                self.failure(when)
        elif kind == "transfer_timeout":
            self.transfer_result(when, "no_answer")

    # ---- flow ----------------------------------------------------------
    def connect(self, t):
        self.connected = True
        self.set_step("detect")
        self.amd_deadline = _r(t + self.p["amd_timeout"])

    def start_verify(self, t):
        self.amd_deadline = None
        self.set_step("verify")
        self.say(t, "greet_verify", "input")

    def start_voicemail(self, t):
        self.beep_deadline = None
        self.closing_outcome = "voicemail_left"
        self.actions.append({"t": _r(t), "do": "say", "prompt": "voicemail"})
        self.prompt = "voicemail"
        self.prompt_end = _r(t + self.p["vm_len"])
        self.after_prompt = "hangup"

    def failure(self, t):
        """Silence or no match in an input step: re-prompt or hand off."""
        self.dtmf_buf = ""
        if self.step_retries < self.p["max_retries"]:
            self.step_retries += 1
            self.retries += 1
            prompt = "retry_verify" if self.step == "verify" else "retry_menu"
            self.say(t, prompt, "input")
        else:
            self.start_transfer(t, "front_desk")

    def start_transfer(self, t, queue):
        self.dtmf_buf = ""
        self.set_step("transfer")
        self.next_queue = queue
        self.say(t, "transfer_notice", "transfer")

    def do_transfer(self, t, queue):
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.transfer_queue = queue
        self.transfer_pending = True
        self.transfer_deadline = _r(t + self.p["transfer_timeout"])

    def transfer_result(self, t, status):
        self.transfer_pending = False
        queue = self.transfer_queue
        if status == "answered":
            self.finish("transferred", t, None)
            self.transferred_to = queue
        elif queue != "front_desk" and not self.tried_fallback:
            self.tried_fallback = True
            self.do_transfer(t, "front_desk")
        else:
            self.closing_outcome = "transfer_failed"
            self.say(t, "transfer_failed", "hangup")

    def check_pin(self, t, digits):
        self.dtmf_buf = ""
        if digits == self.p["pin"]:
            self.verified = True
            self.set_step("menu")
            self.say(t, "menu", "input")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= WRONG_PIN_LIMIT:
            self.closing_outcome = "verify_failed"
            self.say(t, "goodbye", "hangup")
        else:
            self.retries += 1
            self.say(t, "retry_verify", "input")

    def choice(self, t, intent):
        if intent == "hours":
            self.set_step("anything_else")
            self.say(t, "hours", "input")
        else:
            self.start_transfer(t, QUEUES[intent])

    # ---- events --------------------------------------------------------
    def on_amd(self, t, result):
        if self.step != "detect":
            return
        self.amd_deadline = None
        if result == "machine":
            self.amd = "machine"
            self.set_step("vm")
            if not self.p["leave_voicemail"]:
                self.agent_hangup(t, "voicemail_skipped")
            else:
                self.beep_deadline = _r(t + self.p["beep_timeout"])
        else:
            self.amd = result
            self.start_verify(t)

    def on_beep(self, t):
        if self.step == "vm" and self.beep_deadline is not None:
            self.start_voicemail(t)

    def on_hangup(self, t):
        if self.closing_outcome is not None and self.prompt != "voicemail":
            self.finish(self.closing_outcome, t, "caller")
        else:
            self.finish("abandoned", t, "caller")

    def on_input(self, t, kind, value, conf=None):
        if self.step == "detect":
            # Only real speech (not a filler, not low-confidence noise) or a key
            # press means a human answered before the detector decided.
            if kind == "speech":
                tokens = _tokens(value)
                if not tokens or all(tok in FILLERS for tok in tokens):
                    return
                if conf is not None and conf < self.p["min_conf"]:
                    return
            self.amd = "human"
            self.start_verify(t)
            return
        if self.step not in INPUT_STEPS or self.closing_outcome is not None:
            return
        playing = self.prompt is not None
        if playing and self.after_prompt != "input":
            return
        if kind == "speech":
            tokens = _tokens(value)
            if not tokens or all(tok in FILLERS for tok in tokens):
                return
            low = conf is not None and conf < self.p["min_conf"]
            if playing:
                if low:
                    return
                self.interrupts.append({"t": _r(t), "prompt": self.prompt})
                self.prompt = None
                self.after_prompt = None
            elif low:
                self.input_deadline = None
                self.failure(t)
                return
            self.input_deadline = None
            self.on_speech(t, tokens)
        else:
            if playing:
                self.interrupts.append({"t": _r(t), "prompt": self.prompt})
                self.prompt = None
                self.after_prompt = None
            self.input_deadline = None
            self.on_dtmf(t, value)
        # Nothing new was said: keep listening.
        if not self.done and self.prompt is None and self.step in INPUT_STEPS \
                and not self.transfer_pending and self.input_deadline is None:
            self.input_deadline = _r(t + self.p["no_input"])

    def on_speech(self, t, tokens):
        if self.step == "verify":
            ds = _digits(tokens)
            if ds:
                # Spoken digits share the keyed buffer, so a PIN can come in pieces.
                self.dtmf_buf += ds
                if len(self.dtmf_buf) >= len(self.p["pin"]):
                    self.check_pin(t, self.dtmf_buf)
            else:
                self.failure(t)
            return
        intent = _menu_intent(tokens)
        if intent:
            self.choice(t, intent)
        elif self.step == "anything_else" and _is_no(tokens):
            self.closing_outcome = "completed"
            self.say(t, "goodbye", "hangup")
        elif self.step == "anything_else" and _is_yes(tokens):
            self.set_step("menu")
            self.say(t, "menu", "input")
        else:
            self.failure(t)

    def on_dtmf(self, t, digit):
        if self.step == "verify":
            if digit.isdigit():
                self.dtmf_buf += digit
                if len(self.dtmf_buf) >= len(self.p["pin"]):
                    self.check_pin(t, self.dtmf_buf)
            elif digit == "#" and self.dtmf_buf:
                # '#' submits what was keyed so far.
                self.check_pin(t, self.dtmf_buf)
            return
        if digit in DIGIT_CHOICES:
            self.choice(t, DIGIT_CHOICES[digit])
        else:
            self.failure(t)

    def on_transfer(self, t, status, lineno, errors):
        if self.transfer_pending and not self.done:
            self.transfer_result(t, status)
        else:
            errors.append((lineno, "stray_transfer"))

    def end(self, t):
        if t is not None:
            self.advance(t)
        if self.done:
            return
        if not self.connected:
            self.outcome = "no_answer"
            self.ended_at = None if t is None else _r(t)
            self.done = True
            return
        # Anything still under way when the log stops (even a closing prompt such
        # as a voicemail cut off mid-way) is incomplete: we never see its end.
        self.finish("incomplete", t, None)


def _pin_str(pin):
    # An int PIN loses leading zeros; the brief's PINs are 4 digits, so pad back.
    if isinstance(pin, int) and not isinstance(pin, bool) and pin >= 0:
        return str(pin).zfill(4)
    return str(pin)


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    params = {
        "amd_timeout": amd_timeout, "beep_timeout": beep_timeout, "no_input": no_input,
        "max_retries": max_retries, "min_conf": min_conf, "prompt_len": prompt_len,
        "vm_len": vm_len, "transfer_timeout": transfer_timeout, "pin": _pin_str(pin),
        "leave_voicemail": leave_voicemail,
    }
    sim = _Sim(params)
    errors = []
    if lines is None:
        lines = []
    elif isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except TypeError:
        lines = []

    last_t = None
    end_seen = False
    end_t = None
    for idx, raw in enumerate(lines, start=1):
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        if not isinstance(raw, str):
            errors.append((idx, "bad_json"))
            continue
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        ev, code = _validate(s)
        if code is None and end_seen:
            code = "after_end"
        if code is None and last_t is not None and _r(ev["t"]) < last_t:
            code = "out_of_order"
        if code is None and not sim.connected and ev["type"] not in ("connect", "end"):
            code = "before_connect"
        if code is None and sim.connected and ev["type"] == "connect":
            code = "dup_connect"
        if code is not None:
            errors.append((idx, code))
            continue

        t = _r(ev["t"])
        last_t = t
        typ = ev["type"]
        if typ == "end":
            end_seen = True
            end_t = t
            sim.end(t)
            continue
        if typ == "connect":
            sim.connect(t)
            continue
        sim.advance(t)
        if typ == "transfer":
            sim.on_transfer(t, ev["status"], idx, errors)
            continue
        if sim.done:
            continue
        if typ == "amd":
            sim.on_amd(t, ev["result"])
        elif typ == "beep":
            sim.on_beep(t)
        elif typ == "user":
            sim.on_input(t, "speech", ev["text"], ev.get("conf"))
        elif typ == "dtmf":
            sim.on_input(t, "dtmf", ev["digit"])
        elif typ == "hangup":
            sim.on_hangup(t)

    if not end_seen:
        sim.end(last_t)

    return {
        "outcome": sim.outcome,
        "ended_at": sim.ended_at,
        "hung_up_by": sim.hung_up_by,
        "amd": sim.amd,
        "verified": sim.verified,
        "transferred_to": sim.transferred_to,
        "steps": list(sim.steps),
        "actions": list(sim.actions),
        "interrupts": list(sim.interrupts),
        "retries": sim.retries,
        "errors": list(errors),
    }


def _fmt_t(t):
    try:
        return "%.3f" % float(t)
    except (TypeError, ValueError):
        return "-"


def summary(result: dict) -> str:
    r = result if isinstance(result, dict) else {}
    outcome = r.get("outcome") or "-"
    if outcome == "transferred" and r.get("transferred_to"):
        outcome = "%s -> %s" % (outcome, r.get("transferred_to"))
    amd = r.get("amd") or "-"
    verified = "yes" if r.get("verified") else "no"
    errors = r.get("errors") or []
    actions = r.get("actions") or []
    interrupts = r.get("interrupts") or []
    ended = r.get("ended_at")
    # Time column is 6 wide as in the brief; widen it for times of 100 s or more.
    w = max([6] + [len(_fmt_t(a.get("t"))) for a in actions if isinstance(a, dict)])
    out = [
        "CALL SUMMARY",
        "outcome: %s" % outcome,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d"
        % (amd, verified, r.get("retries", 0) or 0, len(interrupts), len(errors)),
        "ended: %s  by: %s" % ("-" if ended is None else _fmt_t(ended), r.get("hung_up_by") or "-"),
        "%*s  %-8s  %s" % (w, "t", "action", "detail"),
    ]
    for a in actions:
        if not isinstance(a, dict):
            continue
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%*s  %-8s  %s" % (w, _fmt_t(a.get("t")), do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for e in errors:
            try:
                ln, code = e[0], e[1]
            except (TypeError, IndexError, KeyError):
                continue
            out.append("  line %s: %s" % (ln, code))
    else:
        out.append("errors: none")
    return "\n".join(out)
