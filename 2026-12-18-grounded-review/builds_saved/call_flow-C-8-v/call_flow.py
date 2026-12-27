"""Replay one outbound voice-agent call from its JSON Lines event log.

Standard library only.  ``run_call`` replays the log and reports what the
agent did; ``summary`` renders the result as a short text report.

Timing model
------------
* Prompts last ``prompt_len`` seconds.  A prompt is "playing" for
  ``start <= t < start + prompt_len``.
* Waits (AMD, beep, no-input, transfer) are inclusive windows: an event at
  exactly the deadline still counts, the timeout fires only after it.
* Agent actions scheduled at the end of a prompt (transfer after
  ``transfer_notice``, hangup after ``goodbye`` / ``transfer_failed`` /
  ``voicemail``) happen at their time, before an event at that same time.
* At ``end`` every timer due at or before the end time fires; nothing after.
"""

import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

FILLERS = {
    "uh", "um", "umm", "uhm", "er", "erm", "ah", "eh", "hmm", "hm", "mm", "mhm",
    "huh", "ok", "okay", "k", "uh-huh", "uhhuh", "mmhmm", "oh",
}

# "oh" / "o" read as 0 only inside a run of other digits (see _spoken_digits).
ZERO_LETTERS = ("oh", "o")
DIGIT_WORDS = {
    "zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3",
    "four": "4", "for": None, "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9",
}

MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
MENU_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "pay",
                "invoice", "charge", "charges"},
    "cancel": {"cancel", "cancellation", "cancelling", "canceling", "unsubscribe"},
    "hours": {"hours", "hour", "open", "opening"},
    "agent": {"agent", "representative", "rep", "human", "person", "operator",
              "someone", "somebody"},
}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done"}
NO_PHRASES = ("that's all", "thats all", "that's it", "thats it", "all set",
              "that is all", "no thanks", "no thank you")
THANKS_PHRASES = ("thanks", "thank you", "thankyou")
# Words that may sit around a single spoken menu key ("option two", "press 1").
KEY_CARRIERS = {"option", "press", "number", "key", "i", "i'll", "ill", "want", "choose",
                "select", "pick", "the", "please", "um", "uh", "ok", "okay"}
# Specific intents win over a generic ask for a person.
INTENT_ORDER = ("billing", "cancel", "hours", "agent")

INPUT_STEPS = ("verify", "menu", "anything_else")
INTERRUPTIBLE = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")
MAX_WRONG_PINS = 3
FALLBACK = "front_desk"


def _r(x):
    return round(float(x), 9)


def _is_num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:       # int too large for a float
        return False


def _tokens(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _parse(raw):
    """Return (event, None) or (None, code)."""
    if not isinstance(raw, str):
        return None, "bad_json"
    try:
        ev = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None, "bad_json"
    if not isinstance(ev, dict):
        return None, "bad_json"
    t = ev.get("t")
    if not _is_num(t) or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return None, "bad_type"
    out = {"t": float(t), "type": typ}
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS or not isinstance(ev.get("result"), str):
            return None, "bad_field"
        out["result"] = ev["result"]
    elif typ == "user":
        text = ev.get("text")
        if not isinstance(text, str):
            return None, "bad_field"
        conf = ev.get("conf")
        if conf is None:
            conf = 1.0
        elif not _is_num(conf) or conf < 0 or conf > 1:
            return None, "bad_field"
        out["text"] = text
        out["conf"] = float(conf)
    elif typ == "dtmf":
        d = ev.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return None, "bad_field"
        out["digit"] = d
    elif typ == "transfer":
        s = ev.get("status")
        if not isinstance(s, str) or s not in TRANSFER_STATUSES:
            return None, "bad_field"
        out["status"] = s
    return out, None


def _digit_tokens(toks):
    """Digit strings in token order; "oh"/"o" count only beside other digits."""
    found = []
    for tok in toks:
        if tok.isdigit():
            found.append(tok)
        elif tok in ZERO_LETTERS:
            found.append(None)          # decided below
        elif DIGIT_WORDS.get(tok):
            found.append(DIGIT_WORDS[tok])
    if all(d is None for d in found):
        return []
    return [("0" if d is None else d) for d in found]


def _spoken_digits(text):
    return "".join(_digit_tokens(_tokens(text)))


def _phrase_in(toks, phrase):
    return (" %s " % phrase) in (" %s " % " ".join(toks))


def _menu_intent(text):
    toks = _tokens(text)
    for intent in INTENT_ORDER:
        if any(tok in MENU_WORDS[intent] for tok in toks):
            return intent
    # a single key, alone or with carrier words: "2", "two", "option two", "press 1"
    keys = [DIGIT_WORDS.get(t) if not t.isdigit() else t
            for t in toks if t.isdigit() or DIGIT_WORDS.get(t)]
    rest = [t for t in toks if not (t.isdigit() or DIGIT_WORDS.get(t))]
    if len(keys) == 1 and keys[0] in MENU_KEYS and all(t in KEY_CARRIERS for t in rest):
        return MENU_KEYS[keys[0]]
    return None


class _Call:
    def __init__(self, amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail):
        self.amd_timeout = float(amd_timeout)
        self.beep_timeout = float(beep_timeout)
        self.no_input = float(no_input)
        self.max_retries = int(max_retries)
        self.min_conf = float(min_conf)
        self.prompt_len = float(prompt_len)
        self.vm_len = float(vm_len)
        self.transfer_timeout = float(transfer_timeout)
        self.pin = str(pin)
        self.leave_voicemail = bool(leave_voicemail)

        self.phase = "pre"          # pre, detect, beep, vm, input, notice, transferring, closing, done
        self.connected = False
        self.step = None
        self.steps = []
        self.actions = []
        self.interrupts = []
        self.retries = 0
        self.step_retries = 0
        self.wrong_pins = 0
        self.keys = ""
        self.amd = None
        self.amd_at = None
        self.verified = False
        self.outcome = None
        self.ended_at = None
        self.hung_up_by = None
        self.transferred_to = None
        self.target = None
        self.tried_fallback = False
        self.prompt = None          # (id, start) of the last prompt said
        self.prompt_cut = False
        # one pending timer: (deadline, kind, agent_action)
        self.timer = None

    # ---- bookkeeping -------------------------------------------------
    def set_step(self, step):
        if step != self.step:
            self.step = step
            self.step_retries = 0
            self.steps.append(step)

    def say(self, t, prompt):
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = (prompt, _r(t))
        self.prompt_cut = False

    def prompt_end(self):
        return _r(self.prompt[1] + self.prompt_len)

    def playing(self, t):
        if self.prompt is None or self.prompt_cut:
            return False
        return self.prompt[1] <= t < self.prompt_end()

    def set_timer(self, deadline, kind, agent):
        self.timer = (_r(deadline), kind, agent)

    def ask(self, t, prompt, step):
        """Say a prompt that waits for an answer."""
        self.set_step(step)
        self.phase = "input"
        self.keys = ""
        self.say(t, prompt)
        self.set_timer(self.prompt_end() + self.no_input, "no_input", False)

    def hangup(self, t):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(t, "agent")

    def finish(self, t, by):
        self.phase = "done"
        self.timer = None
        self.ended_at = _r(t)
        self.hung_up_by = by

    def close(self, t, prompt, outcome):
        """Say a closing prompt; the agent hangs up when it ends."""
        self.outcome = outcome
        self.phase = "closing"
        self.say(t, prompt)
        self.set_timer(self.prompt_end(), "hangup", True)

    # ---- timers -------------------------------------------------------
    def advance(self, t, inclusive):
        while self.timer is not None:
            deadline, kind, agent = self.timer
            if deadline < t or (deadline == t and (agent or inclusive)):
                self.timer = None
                self.fire(deadline, kind)
            else:
                break

    def fire(self, t, kind):
        if kind == "amd":
            self.amd = "unknown"
            self.human(t)
        elif kind == "beep":
            self.start_voicemail(t)
        elif kind == "vm_done":
            self.outcome = "voicemail_left"
            self.hangup(t)
        elif kind == "hangup":
            self.hangup(t)
        elif kind == "transfer":
            self.do_transfer(t, self.target)
        elif kind == "transfer_wait":
            self.transfer_status(t, "no_answer")
        elif kind == "no_input":
            self.silence(t)

    # ---- flow -----------------------------------------------------------
    def connect(self, t):
        self.connected = True
        self.phase = "detect"
        self.set_step("detect")
        self.set_timer(t + self.amd_timeout, "amd", False)

    def human(self, t):
        self.ask(t, "greet_verify", "verify")

    def machine(self, t):
        self.amd = "machine"
        self.amd_at = t
        self.set_step("vm")
        if not self.leave_voicemail:
            self.outcome = "voicemail_skipped"
            self.hangup(t)
            return
        self.phase = "beep"
        self.set_timer(t + self.beep_timeout, "beep", False)

    def start_voicemail(self, t):
        self.phase = "vm"
        self.say(t, "voicemail")
        self.set_timer(t + self.vm_len, "vm_done", True)

    def start_transfer(self, t, target):
        self.set_step("transfer")
        self.phase = "notice"
        self.target = target
        self.say(t, "transfer_notice")
        self.set_timer(self.prompt_end(), "transfer", True)

    def do_transfer(self, t, target):
        self.phase = "transferring"
        self.target = target
        if target == FALLBACK:
            self.tried_fallback = True
        self.actions.append({"t": _r(t), "do": "transfer", "to": target})
        self.set_timer(t + self.transfer_timeout, "transfer_wait", False)

    def transfer_status(self, t, status):
        self.timer = None
        if status == "answered":
            self.outcome = "transferred"
            self.transferred_to = self.target
            self.finish(t, None)
        elif not self.tried_fallback:
            self.do_transfer(t, FALLBACK)
        else:
            self.close(t, "transfer_failed", "transfer_failed")

    def no_match(self, t):
        if self.step == "anything_else":
            self.set_step("menu")
        if self.step_retries >= self.max_retries:
            self.start_transfer(t, FALLBACK)
            return
        self.step_retries += 1
        self.retries += 1
        self.ask(t, "retry_verify" if self.step == "verify" else "retry_menu", self.step)

    def silence(self, t):
        if self.step == "verify" and self.keys:
            self.check_pin(t, self.keys)
        else:
            self.no_match(t)

    def check_pin(self, t, code):
        self.keys = ""
        if code == self.pin:
            self.verified = True
            self.ask(t, "menu", "menu")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= MAX_WRONG_PINS:
            self.close(t, "goodbye", "verify_failed")
        else:
            # a wrong PIN is a no-match: it re-prompts within the same max_retries cap
            self.no_match(t)

    def choose(self, t, intent):
        if intent == "hours":
            self.ask(t, "hours", "anything_else")
        else:
            self.start_transfer(t, QUEUES[intent])

    def wait_more(self, t):
        self.set_timer(t + self.no_input, "no_input", False)

    def handle_input(self, t, ev):
        if ev["type"] == "user":
            if ev["conf"] < self.min_conf:
                kind = "low"
            elif all(tok in FILLERS for tok in _tokens(ev["text"])):
                kind = "filler"
            else:
                kind = "speech"
        else:
            kind = "key"
        if self.playing(t):
            if kind in ("low", "filler") or self.prompt[0] not in INTERRUPTIBLE:
                return
            self.interrupts.append({"t": _r(t), "prompt": self.prompt[0]})
            self.prompt_cut = True
        elif kind == "filler":
            return
        elif kind == "low":
            self.no_match(t)
            return

        if self.step == "verify":
            if kind == "key":
                d = ev["digit"]
                if d == "*":
                    self.keys = ""
                    self.wait_more(t)
                elif d == "#":
                    if self.keys:
                        self.check_pin(t, self.keys)
                    else:
                        self.no_match(t)
                else:
                    self.keys += d
                    if len(self.keys) >= len(self.pin):
                        self.check_pin(t, self.keys)
                    else:
                        self.wait_more(t)
            else:
                digits = _spoken_digits(ev["text"])
                if not digits:
                    self.no_match(t)
                elif len(digits) >= len(self.pin):
                    # a whole PIN in one utterance stands on its own
                    self.check_pin(t, digits)
                else:
                    # part of a PIN: keep it with earlier digits, spoken or keyed
                    self.keys += digits
                    if len(self.keys) >= len(self.pin):
                        self.check_pin(t, self.keys)
                    else:
                        self.wait_more(t)
            return

        if kind == "key":
            intent = MENU_KEYS.get(ev["digit"])
        else:
            intent = _menu_intent(ev["text"])
        if intent:
            self.choose(t, intent)
            return
        if self.step == "anything_else" and kind == "speech":
            toks = _tokens(ev["text"])
            tset = set(toks)
            yes = bool(tset & YES_WORDS)
            no = bool(tset & NO_WORDS)
            if any(_phrase_in(toks, p) for p in NO_PHRASES) or (no and not yes):
                self.close(t, "goodbye", "completed")
                return
            if yes and not no:
                self.ask(t, "menu", "menu")
                return
            if not yes and any(_phrase_in(toks, p) for p in THANKS_PHRASES):
                self.close(t, "goodbye", "completed")
                return
        self.no_match(t)

    def event(self, ev):
        t = ev["t"]
        typ = ev["type"]
        if typ == "connect":
            self.connect(t)
            return
        if self.phase == "done":
            return
        if typ == "hangup":
            if self.outcome is None:
                self.outcome = "abandoned"
            self.finish(t, "caller")
        elif typ == "amd":
            if self.phase == "detect":
                self.timer = None
                if ev["result"] == "machine":
                    self.machine(t)
                else:
                    self.amd = ev["result"]
                    self.human(t)
        elif typ == "beep":
            if self.phase == "beep":
                self.timer = None
                self.start_voicemail(t)
        elif typ in ("user", "dtmf"):
            if self.phase == "detect":
                if typ == "dtmf" or ev["conf"] >= self.min_conf:
                    self.timer = None
                    self.amd = "human"
                    self.human(t)
            elif self.phase == "input":
                self.handle_input(t, ev)
        elif typ == "transfer":
            self.transfer_status(t, ev["status"])


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    errors = []
    last_t = None
    end_t = None
    seen_end = False
    if lines is None:
        lines = []
    elif isinstance(lines, str):
        lines = lines.splitlines()

    for n, raw in enumerate(lines, 1):
        if isinstance(raw, bytes):
            try:
                raw = raw.decode("utf-8")
            except UnicodeDecodeError:
                errors.append((n, "bad_json"))
                continue
        if isinstance(raw, str):
            s = raw.strip().lstrip("\ufeff").strip()
            if not s or s.startswith("#"):
                continue
            raw = s
        ev, code = _parse(raw)
        if code is None and seen_end:
            code = "after_end"
        if code is None and last_t is not None and ev["t"] < last_t:
            code = "out_of_order"
        if code is None:
            typ = ev["type"]
            if typ != "end":
                # time passes even if this line turns out to be stray
                call.advance(ev["t"], inclusive=False)
            last_t = ev["t"]
            if typ == "connect" and call.connected:
                code = "dup_connect"
            elif typ not in ("connect", "end") and not call.connected:
                code = "before_connect"
            elif typ == "transfer" and call.phase != "transferring":
                code = "stray_transfer"
        if code is not None:
            errors.append((n, code))
            continue

        t = ev["t"]
        last_t = t
        if ev["type"] == "end":
            call.advance(t, inclusive=True)
            seen_end = True
            end_t = t
            continue
        call.event(ev)

    outcome = call.outcome
    if outcome is None:
        outcome = "incomplete" if call.connected else "no_answer"
    ended_at = call.ended_at
    if ended_at is None:
        if end_t is not None:
            ended_at = _r(end_t)
        elif last_t is not None:
            ended_at = _r(last_t)

    return {
        "outcome": outcome,
        "ended_at": ended_at,
        "hung_up_by": call.hung_up_by,
        "amd": call.amd,
        "verified": call.verified,
        "transferred_to": call.transferred_to,
        "steps": list(call.steps),
        "actions": call.actions,
        "interrupts": call.interrupts,
        "retries": call.retries,
        "errors": errors,
    }


def _fmt_t(t):
    if t is None:
        return "-"
    try:
        return "%.3f" % float(t)
    except (TypeError, ValueError):
        return str(t)


def summary(result: dict) -> str:
    r = result or {}
    outcome = r.get("outcome") or "-"
    if r.get("transferred_to"):
        outcome = "%s -> %s" % (outcome, r["transferred_to"])
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        "outcome: %s" % outcome,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            r.get("amd") or "-",
            "yes" if r.get("verified") else "no",
            r.get("retries", 0),
            len(r.get("interrupts") or []),
            len(errors),
        ),
        "ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"),
        "     t  action    detail",
    ]
    for a in r.get("actions") or []:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        ts = _fmt_t(a.get("t"))
        out.append(("%6s  %-10s%s" % (ts, do, detail)).rstrip())
    out.append("errors:")
    for item in errors:
        ln, code = item[0], item[1]
        out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
