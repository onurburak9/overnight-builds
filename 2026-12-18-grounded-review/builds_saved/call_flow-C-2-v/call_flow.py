"""Replay one outbound voice-agent call from its JSON Lines event log.

Standard library only. ``run_call`` never raises on bad input: malformed or
misplaced lines are recorded in ``errors`` as ``(line_number, code)`` and skipped.
"""

import copy
import json
import math

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

INPUT_PROMPTS = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")

FILLER = {"uh", "uhh", "um", "umm", "er", "erm", "ah", "oh", "hmm", "hm", "mm",
          "mhm", "huh", "ok", "okay"}
DIGIT_WORDS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3",
               "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
               "nine": "9"}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
MENU_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "pay", "invoice",
                "balance", "charge", "charges"},
    "cancel": {"cancel", "cancellation", "canceling", "cancelling", "cancelled",
               "canceled", "unsubscribe"},
    "hours": {"hours", "hour", "open", "opening", "closing", "schedule"},
    "agent": {"agent", "representative", "rep", "person", "human", "operator",
              "someone", "somebody", "front", "desk", "staff"},
}
NO_WORDS = {"no", "nope", "nah", "nothing", "none", "bye", "goodbye", "done", "thats"}
# Words that may surround a bare menu digit ("option one", "press 1 please").
MENU_STOP = FILLER | {"press", "number", "option", "key", "please", "thanks", "thank",
                      "you", "select", "choose", "the"}
# ASR homophones of digits, used only when the whole utterance is a digit string.
DIGIT_HOMOPHONES = {"for": "4", "fore": "4", "to": "2", "too": "2", "won": "1", "ate": "8"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}


def _r(x):
    return round(float(x), 9)


def _tokens(text):
    text = text.lower().replace("'", "").replace("\u2019", "")
    return "".join(c if c.isalnum() else " " for c in text).split()


def _is_filler(text):
    toks = _tokens(text)
    return all(tok in FILLER for tok in toks)  # empty text counts as filler


def _digits(text):
    toks = _tokens(text)
    all_digits = bool(toks) and all(
        (t.isascii() and t.isdigit()) or t in DIGIT_WORDS or t in DIGIT_HOMOPHONES
        for t in toks)
    out = []
    for tok in toks:
        if tok.isascii() and tok.isdigit():
            out.append(tok)
        elif tok in DIGIT_WORDS and tok not in ("o", "oh"):
            out.append(DIGIT_WORDS[tok])
        elif tok in ("o", "oh") and out:
            out.append("0")  # "oh" counts as zero only inside a number
        elif all_digits and tok in DIGIT_HOMOPHONES:
            out.append(DIGIT_HOMOPHONES[tok])  # "one two three for"
    return "".join(out)


def _menu_intent(text):
    """Menu choice in ``text``, or None.

    Every intent word counts, not just the first: billing / cancel / agent beat
    hours (whose words such as "open" are weak), then the earliest word wins.
    A bare digit counts when it is the only word besides filler and politeness.
    """
    toks = _tokens(text)
    hits = []
    for tok in toks:
        for key, words in MENU_WORDS.items():
            if tok in words and key not in hits:
                hits.append(key)
    strong = [h for h in hits if h != "hours"]
    if strong:
        return strong[0]
    if hits:
        return hits[0]
    toks = [t for t in toks if t not in MENU_STOP]
    if len(toks) == 1:
        d = toks[0] if toks[0].isdigit() else DIGIT_WORDS.get(toks[0])
        if d in MENU_KEYS:
            return MENU_KEYS[d]
    return None


def _is_num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:  # an int too large for a float
        return False


def _meaningful(e, min_conf):
    """Is a user event real speech (not filler, not below min_conf)?"""
    conf = e.get("conf")
    conf = 1.0 if conf is None else conf
    return not _is_filler(e["text"]) and conf >= min_conf


def _check(obj):
    """Return an error code for a parsed event, or None if it is well formed."""
    if not isinstance(obj, dict):
        return "bad_json"
    t = obj.get("t")
    if not _is_num(t) or t < 0:
        return "bad_t"
    typ = obj.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return "bad_type"
    if typ == "amd" and obj.get("result") not in AMD_RESULTS:
        return "bad_field"
    if typ == "user":
        if not isinstance(obj.get("text"), str):
            return "bad_field"
        if "conf" in obj and obj["conf"] is not None:
            c = obj["conf"]
            if not _is_num(c) or not 0 <= c <= 1:
                return "bad_field"
    if typ == "dtmf":
        d = obj.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return "bad_field"
    if typ == "transfer" and obj.get("status") not in TRANSFER_STATUSES:
        return "bad_field"
    return None


class _Call:
    def __init__(self, p):
        self.p = p
        self.state = "idle"
        self.outcome = None
        self.ended_at = None
        self.hung_up_by = None
        self.amd = None
        self.verified = False
        self.transferred_to = None
        self.steps = []
        self.actions = []
        self.interrupts = []
        self.retries = 0
        # timers
        self.deadline = None
        # prompt being played
        self.prompt = None
        self.prompt_start = None
        self.prompt_end = None
        self.interrupted = False
        # per-step state
        self.step_retries = 0
        self.wrong_pins = 0
        self.dtmf_buf = ""
        self.target = None
        self.fallback_used = False
        self.pending_transfer = False

    # ----- helpers -------------------------------------------------------
    @property
    def finished(self):
        return self.state == "done"

    def enter_step(self, name):
        if not self.steps or self.steps[-1] != name:
            self.steps.append(name)
            self.step_retries = 0

    def say(self, prompt, t):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_start = t
        self.prompt_end = _r(t + self.p["prompt_len"])
        self.interrupted = False
        if prompt in INPUT_PROMPTS:
            self.deadline = _r(self.prompt_end + self.p["no_input"])

    def finish(self, outcome, t, by):
        self.outcome = outcome
        self.ended_at = None if t is None else _r(t)
        self.hung_up_by = by
        self.state = "done"
        self.deadline = None

    def agent_hangup(self, outcome, t):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(outcome, t, "agent")

    def close_with(self, prompt, outcome, t):
        """Say a last prompt, then hang up when it ends."""
        self.say(prompt, t)
        self.outcome = outcome
        self.state = "closing"
        self.deadline = self.prompt_end

    def transfer(self, to, t):
        self.actions.append({"t": _r(t), "do": "transfer", "to": to})
        self.target = to
        self.pending_transfer = True
        self.state = "transfer"
        self.deadline = _r(t + self.p["transfer_timeout"])

    # ----- flow ----------------------------------------------------------
    def connect(self, t):
        self.state = "detect"
        self.enter_step("detect")
        self.deadline = _r(t + self.p["amd_timeout"])

    def start_human(self, t):
        self.enter_step("verify")
        self.state = "verify"
        self.dtmf_buf = ""
        self.say("greet_verify", t)

    def start_machine(self, t):
        self.enter_step("vm")
        if not self.p["leave_voicemail"]:
            self.agent_hangup("voicemail_skipped", t)
            return
        self.state = "beep_wait"
        self.deadline = _r(t + self.p["beep_timeout"])

    def start_voicemail(self, t):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": "voicemail"})
        self.state = "vm_play"
        self.deadline = _r(t + self.p["vm_len"])

    def start_menu(self, t):
        self.enter_step("menu")
        self.state = "menu"
        self.say("menu", t)

    def handoff(self, queue, t):
        self.enter_step("transfer")
        self.state = "notice"
        self.target = queue
        self.say("transfer_notice", t)
        self.deadline = self.prompt_end

    def no_match(self, t):
        """Silence or unrecognised input in verify/menu: re-prompt or hand off."""
        if self.step_retries < self.p["max_retries"]:
            self.step_retries += 1
            self.retries += 1
            self.dtmf_buf = ""
            self.say("retry_verify" if self.state == "verify" else "retry_menu", t)
        else:
            self.handoff("front_desk", t)

    def submit_pin(self, digits, t):
        self.dtmf_buf = ""
        if digits == str(self.p["pin"]):
            self.verified = True
            self.start_menu(t)
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.close_with("goodbye", "verify_failed", t)
        else:
            # A re-prompt, so it counts in ``retries``; the PIN has its own
            # three-strike limit, so it does not use up ``max_retries``.
            self.retries += 1
            self.say("retry_verify", t)

    def choose(self, intent, t):
        if intent == "hours":
            self.enter_step("anything_else")
            self.state = "anything_else"
            self.say("hours", t)
        else:
            self.handoff(QUEUES[intent], t)

    def transfer_result(self, status, t):
        self.pending_transfer = False
        if status == "answered":
            self.transferred_to = self.target
            self.finish("transferred", t, None)
        elif self.target != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.transfer("front_desk", t)
        else:
            self.close_with("transfer_failed", "transfer_failed", t)

    # ----- timers --------------------------------------------------------
    def fire(self):
        t = self.deadline
        self.deadline = None
        s = self.state
        if s == "detect":
            self.amd = "unknown"
            self.start_human(t)
        elif s == "beep_wait":
            self.start_voicemail(t)
        elif s == "vm_play":
            self.agent_hangup("voicemail_left", t)
        elif s == "closing":
            self.agent_hangup(self.outcome, t)
        elif s == "notice":
            self.transfer(self.target, t)
        elif s == "transfer":
            self.transfer_result("no_answer", t)
        elif s == "verify":
            if self.dtmf_buf:
                self.submit_pin(self.dtmf_buf, t)
            else:
                self.no_match(t)
        elif s == "menu":
            self.no_match(t)
        elif s == "anything_else":
            self.close_with("goodbye", "completed", t)

    def advance(self, t, inclusive):
        while self.deadline is not None and not self.finished and (
                self.deadline < t or (inclusive and self.deadline <= t)):
            self.fire()

    def pending_transfer_at(self, t):
        """Is a transfer waiting for its result at time t (after due timers fire)?

        Checked on a copy, so a rejected line leaves the call untouched.
        """
        probe = copy.deepcopy(self)
        probe.advance(t, inclusive=False)
        return probe.state == "transfer" and probe.pending_transfer

    # ----- input ---------------------------------------------------------
    def handle_input(self, e, t):
        s = self.state
        playing = (self.prompt in INPUT_PROMPTS and not self.interrupted
                   and self.prompt_start is not None
                   and self.prompt_start <= t < self.prompt_end)
        if e["type"] == "user":
            text = e["text"]
            conf = e.get("conf")
            conf = 1.0 if conf is None else conf
            filler = _is_filler(text)
            low = conf < self.p["min_conf"]
            if filler:
                return
            if playing:
                if low:
                    return
                self.interrupts.append({"t": t, "prompt": self.prompt})
                self.interrupted = True
            elif low:
                self.no_match(t) if s != "anything_else" else self.start_menu(t)
                return
            if s == "verify":
                self.dtmf_buf = ""
                d = _digits(text)
                if d and len(d) == len(str(self.p["pin"])):
                    self.submit_pin(d, t)
                else:
                    self.no_match(t)
            elif s == "menu":
                intent = _menu_intent(text)
                if intent:
                    self.choose(intent, t)
                else:
                    self.no_match(t)
            else:  # anything_else
                intent = _menu_intent(text)
                if intent:  # "yes billing please" goes to billing
                    self.choose(intent, t)
                elif set(_tokens(text)) & NO_WORDS:
                    self.close_with("goodbye", "completed", t)
                else:  # yes, or unclear: back to the menu
                    self.start_menu(t)
        else:  # dtmf
            d = e["digit"]
            if playing:
                self.interrupts.append({"t": t, "prompt": self.prompt})
                self.interrupted = True
            if s == "verify":
                if d == "*":
                    self.dtmf_buf = ""
                    self.deadline = _r(t + self.p["no_input"])
                elif d == "#":
                    if self.dtmf_buf:
                        self.submit_pin(self.dtmf_buf, t)
                    else:
                        self.no_match(t)
                else:
                    self.dtmf_buf += d
                    if len(self.dtmf_buf) >= max(1, len(str(self.p["pin"]))):
                        self.submit_pin(self.dtmf_buf, t)
                    else:
                        self.deadline = _r(t + self.p["no_input"])
            elif d in MENU_KEYS:
                self.choose(MENU_KEYS[d], t)
            elif s == "menu":
                self.no_match(t)
            else:
                self.start_menu(t)

    def event(self, e):
        t = _r(e["t"])
        typ = e["type"]
        self.advance(t, inclusive=False)
        if self.finished:
            return
        s = self.state
        if typ == "connect":
            self.connect(t)
        elif typ == "hangup":
            if s == "closing":
                self.ended_at = t
                self.hung_up_by = "caller"
                self.state = "done"
                self.deadline = None
            else:
                self.finish("abandoned", t, "caller")
        elif typ == "amd":
            if s == "detect":
                self.amd = e["result"]
                self.deadline = None
                if e["result"] == "machine":
                    self.start_machine(t)
                else:
                    self.start_human(t)
        elif typ == "beep":
            if s == "beep_wait":
                self.deadline = None
                self.start_voicemail(t)
        elif typ == "transfer":
            if s == "transfer":
                self.transfer_result(e["status"], t)
        elif typ in ("user", "dtmf"):
            if s == "detect":
                if typ == "user" and not _meaningful(e, self.p["min_conf"]):
                    return  # filler or noise is not "the person spoke first"
                self.amd = "human"
                self.deadline = None
                self.start_human(t)
            elif s in ("verify", "menu", "anything_else"):
                self.handle_input(e, t)

    def close_log(self, t, saw_end, connected):
        if t is not None:
            self.advance(t, inclusive=True)
        if self.state == "closing":
            self.fire()  # the last prompt always ends in the agent's hangup
        if self.finished:
            return
        if saw_end and not connected:
            self.finish("no_answer", t, None)
        else:
            self.finish("incomplete", t, None)


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2,
             min_conf=0.6, prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0,
             pin="1234", leave_voicemail=True) -> dict:
    params = dict(amd_timeout=amd_timeout, beep_timeout=beep_timeout, no_input=no_input,
                  max_retries=max_retries, min_conf=min_conf, prompt_len=prompt_len,
                  vm_len=vm_len, transfer_timeout=transfer_timeout, pin=pin,
                  leave_voicemail=leave_voicemail)
    call = _Call(params)
    errors = []
    if lines is None:
        lines = []
    elif isinstance(lines, bytes):
        lines = lines.decode("utf-8", "replace").splitlines()
    elif isinstance(lines, str):
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except TypeError:
        lines = []

    last_t = None
    saw_end = False
    connected = False
    end_t = None

    for n, raw in enumerate(lines, 1):
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        if not isinstance(raw, str):
            errors.append((n, "bad_json"))
            continue
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        try:
            obj = json.loads(text)
        except (ValueError, RecursionError):
            errors.append((n, "bad_json"))
            continue
        code = _check(obj)
        if code:
            errors.append((n, code))
            continue
        if saw_end:
            errors.append((n, "after_end"))
            continue
        t = _r(obj["t"])
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        typ = obj["type"]
        if typ == "end":
            saw_end = True
            end_t = last_t = t
            continue
        if typ == "connect":
            if connected:
                errors.append((n, "dup_connect"))
                continue
            connected = True
        elif not connected:
            errors.append((n, "before_connect"))
            continue
        elif typ == "transfer" and not call.pending_transfer_at(t):
            errors.append((n, "stray_transfer"))
            continue
        last_t = t  # only accepted events move the clock
        call.event(obj)

    call.close_log(end_t if saw_end else last_t, saw_end, connected)

    return {
        "outcome": call.outcome,
        "ended_at": call.ended_at,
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
    return "-" if t is None else "%.3f" % t


def summary(result: dict) -> str:
    r = result if isinstance(result, dict) else {}
    outcome = r.get("outcome") or "-"
    if r.get("transferred_to"):
        outcome = "%s -> %s" % (outcome, r["transferred_to"])
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        "outcome: %s" % outcome,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            r.get("amd") or "-", "yes" if r.get("verified") else "no",
            r.get("retries", 0), len(r.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"),
        "%6s  %-8s  %s" % ("t", "action", "detail"),
    ]
    for a in r.get("actions") or []:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        t = a.get("t")
        ts = "%6.3f" % t if isinstance(t, (int, float)) else "%6s" % "-"
        out.append(("%s  %-8s  %s" % (ts, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for item in errors:
            try:
                n, code = item
            except (TypeError, ValueError):
                continue
            out.append("  line %s: %s" % (n, code))
    return "\n".join(out)
