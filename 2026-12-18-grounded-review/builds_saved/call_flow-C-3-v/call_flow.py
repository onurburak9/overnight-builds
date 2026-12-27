"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a short text report.

Timing model
------------
Events are processed in log order. The agent's own deadlines (AMD timeout,
beep timeout, end of a prompt, silence after a prompt, transfer timeout) fire
before an event whose time is strictly later than the deadline. An event at
exactly a deadline counts as arriving in time ("wait up to X" is inclusive).
The ``end`` event fires every deadline at or before its time, then closes the
log; a call still in progress at that point is ``incomplete``.
"""

import json
import math
import re
import unicodedata

__all__ = ["run_call", "summary"]

EVENT_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}
DTMF_DIGITS = set("0123456789*#")

# Prompts the caller may talk over (barge-in). The others play to the end.
INTERRUPTIBLE = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}

FILLERS = {
    "uh", "uhh", "um", "umm", "uh-huh", "huh", "hmm", "hm", "mm", "mhm", "mmm",
    "ok", "okay", "ah", "er", "erm", "oh",
}

DIGIT_WORDS = {
    "zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}

MENU_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "invoice"},
    "cancel": {"cancel", "cancellation", "canceling", "cancelling", "cancelled", "canceled"},
    "hours": {"hours", "open", "opening"},
    "agent": {"agent", "representative", "operator", "person", "human", "someone"},
}
# Words that also turn up in ordinary sentences ("open a new line", "a person to fix my
# bill"). They pick a menu option only when no other option word is in the utterance.
WEAK_MENU_WORDS = {"open", "opening", "person", "human", "someone"}
NEGATIONS = {"not", "don't", "dont", "never"}
ZERO_WORDS = {"oh", "o"}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "correct"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done"}
NO_PHRASES = ("that's all", "that is all", "that's it", "that is it", "all set")


def _r(x):
    return round(float(x), 9)


def _tokens(text):
    toks = re.findall(r"[a-z]+(?:[-'][a-z]+)*|\d", text.lower())
    # Any Unicode decimal digit (full-width, Arabic-Indic, ...) becomes its ASCII digit.
    return [str(unicodedata.digit(tok)) if len(tok) == 1 and tok.isdigit() else tok
            for tok in toks]


def _is_filler(text):
    toks = _tokens(text)
    return not toks or all(tok in FILLERS for tok in toks)


def _digits(text, want=None):
    """Digits spoken or written in ``text``.

    "oh" is both a filler and the digit zero. When ``want`` (the expected number of
    digits) is given and the utterance has too many, a leading or trailing "oh" is
    taken as the filler ("oh, one two three four" -> "1234").
    """
    out = []  # (token, digit)
    for tok in _tokens(text):
        if tok.isdigit():
            out.append((tok, tok))
        elif tok in DIGIT_WORDS:
            out.append((tok, DIGIT_WORDS[tok]))
    if want is not None:
        while len(out) > want and out and out[0][0] in ZERO_WORDS:
            out.pop(0)
        while len(out) > want and out and out[-1][0] in ZERO_WORDS:
            out.pop()
    return "".join(d for _, d in out)


def _menu_choice(text):
    toks = _tokens(text)
    weak = None
    for i, tok in enumerate(toks):
        if i > 0 and toks[i - 1] in NEGATIONS:
            continue  # "not billing"
        for choice, words in MENU_WORDS.items():
            if tok in words:
                if tok not in WEAK_MENU_WORDS:
                    return choice
                if weak is None:
                    weak = choice
    if weak is not None:
        return weak
    d = _digits(text, want=1)
    if len(d) == 1 and d in MENU_KEYS:
        return MENU_KEYS[d]
    return None


def _yes_no(text):
    low = text.lower()
    for tok in _tokens(text):
        if tok in YES_WORDS:
            return "yes"
        if tok in NO_WORDS:
            return "no"
    if any(p in low for p in NO_PHRASES):
        return "no"
    return None


def _is_number(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:  # an int beyond float range
        return False


def _parse(raw):
    """Return None (skip), ("err", code) or the event dict."""
    if not isinstance(raw, str):
        return ("err", "bad_json")
    s = raw.strip()
    if not s or s.startswith("#"):
        return None
    try:
        ev = json.loads(s)
    except (ValueError, RecursionError):
        return ("err", "bad_json")
    if not isinstance(ev, dict):
        return ("err", "bad_json")
    t = ev.get("t")
    if not _is_number(t) or t < 0:
        return ("err", "bad_t")
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return ("err", "bad_type")
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS:
            return ("err", "bad_field")
    elif typ == "user":
        if not isinstance(ev.get("text"), str):
            return ("err", "bad_field")
        if "conf" in ev:
            c = ev["conf"]
            if not _is_number(c) or c < 0 or c > 1:
                return ("err", "bad_field")
    elif typ == "dtmf":
        d = ev.get("digit")
        if not isinstance(d, str) or d not in DTMF_DIGITS:
            return ("err", "bad_field")
    elif typ == "transfer":
        if ev.get("status") not in TRANSFER_STATUSES:
            return ("err", "bad_field")
    return ev


class _Call:
    def __init__(self, p):
        self.p = p
        self.outcome = None
        self.ended_at = None
        self.hung_up_by = None
        self.amd = None
        self.verified = None
        self.transferred_to = None
        self.steps = []
        self.actions = []
        self.interrupts = []
        self.retries = 0
        self.errors = []

        self.connected = False
        self.done = False
        self.mode = None          # detect, vm_wait, vm_play, input, busy, transferring
        self.timer = None         # (due, kind)
        self.prompt = None        # (id, end)
        self.pending = None       # outcome to record when the agent hangs up
        self.step_retries = 0
        self.wrong_pins = 0
        self.keyed = ""
        self.queue = None
        self.tried = set()
        self.early_beep = False   # a beep heard before the AMD result

    # ---- bookkeeping -------------------------------------------------
    def enter(self, step):
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)
            self.step_retries = 0

    @property
    def step(self):
        return self.steps[-1] if self.steps else None

    def say(self, t, pid, length=None):
        length = self.p["prompt_len"] if length is None else length
        self.actions.append({"t": _r(t), "do": "say", "prompt": pid})
        end = _r(t + length)
        self.prompt = (pid, end)
        return end

    def ask(self, t, pid):
        end = self.say(t, pid)
        self.mode = "input"
        self.keyed = ""
        self.timer = (_r(end + self.p["no_input"]), "no_input")

    def finish_with(self, t, pid, outcome, length=None):
        end = self.say(t, pid, length)
        self.mode = "busy" if pid != "voicemail" else "vm_play"
        self.pending = outcome
        self.timer = (end, "hangup")

    def close(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.done = True
        self.timer = None
        self.mode = None

    def agent_hangup(self, t):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.close(t, self.pending, "agent")

    # ---- flow pieces -------------------------------------------------
    def start_verify(self, t):
        self.enter("verify")
        self.verified = False
        self.wrong_pins = 0
        self.ask(t, "greet_verify")

    def start_transfer(self, t, queue):
        self.enter("transfer")
        self.queue = queue
        end = self.say(t, "transfer_notice")
        self.mode = "busy"
        self.timer = (end, "do_transfer")

    def do_transfer(self, t):
        self.actions.append({"t": _r(t), "do": "transfer", "to": self.queue})
        self.tried.add(self.queue)
        self.mode = "transferring"
        self.prompt = None
        self.timer = (_r(t + self.p["transfer_timeout"]), "transfer_timeout")

    def transfer_failed(self, t):
        if "front_desk" not in self.tried:
            self.queue = "front_desk"
            self.do_transfer(t)
        else:
            self.finish_with(t, "transfer_failed", "transfer_failed")

    def fail(self, t):
        """Silence or no match in an input step."""
        self.keyed = ""
        if self.step_retries < self.p["max_retries"]:
            self.step_retries += 1
            self.retries += 1
            self.ask(t, "retry_verify" if self.step == "verify" else "retry_menu")
        else:
            self.start_transfer(t, "front_desk")

    def pin_attempt(self, t, digits):
        self.keyed = ""
        if digits == self.p["pin"]:
            self.verified = True
            self.enter("menu")
            self.ask(t, "menu")
        else:
            self.wrong_pins += 1
            if self.wrong_pins >= 3:
                self.finish_with(t, "goodbye", "verify_failed")
            else:
                self.retries += 1
                self.ask(t, "retry_verify")

    def choose(self, t, choice):
        if choice == "hours":
            self.enter("anything_else")
            self.ask(t, "hours")
        else:
            self.start_transfer(t, QUEUES[choice])

    def barge(self, t):
        if self.prompt is not None:
            pid, end = self.prompt
            if t < end and pid in INTERRUPTIBLE:
                self.interrupts.append({"t": _r(t), "prompt": pid})
            self.prompt = None

    # ---- time ----------------------------------------------------------
    def advance(self, t, inclusive=False):
        while not self.done and self.timer is not None:
            due, kind = self.timer
            if not (due < t or (inclusive and due <= t)):
                break
            self.timer = None
            self.fire(due, kind)

    def fire(self, t, kind):
        if kind == "amd_timeout":
            self.amd = "unknown"
            self.start_verify(t)
        elif kind == "beep_timeout":
            self.finish_with(t, "voicemail", "voicemail_left", self.p["vm_len"])
        elif kind == "hangup":
            self.agent_hangup(t)
        elif kind == "do_transfer":
            self.do_transfer(t)
        elif kind == "transfer_timeout":
            self.transfer_failed(t)
        elif kind == "no_input":
            self.fail(t)

    # ---- events --------------------------------------------------------
    def connect(self, t):
        self.connected = True
        self.enter("detect")
        self.mode = "detect"
        self.timer = (_r(t + self.p["amd_timeout"]), "amd_timeout")

    def machine(self, t):
        self.enter("vm")
        if not self.p["leave_voicemail"]:
            self.pending = "voicemail_skipped"
            self.agent_hangup(t)
            return
        if self.early_beep:
            self.finish_with(t, "voicemail", "voicemail_left", self.p["vm_len"])
            return
        self.mode = "vm_wait"
        self.timer = (_r(t + self.p["beep_timeout"]), "beep_timeout")

    def event(self, ev):
        t = float(ev["t"])
        typ = ev["type"]
        self.advance(t)
        if self.done:
            return
        if typ == "hangup":
            if self.pending is not None and self.mode in ("busy", "vm_play"):
                self.close(t, self.pending, "caller")
            else:
                self.close(t, "abandoned", "caller")
            return
        mode = self.mode
        if mode == "detect":
            if typ == "amd":
                self.amd = ev["result"]
                if ev["result"] == "machine":
                    self.machine(t)
                else:
                    self.start_verify(t)
            elif typ == "user":
                if ev.get("conf", 1.0) >= self.p["min_conf"] and _tokens(ev["text"]):
                    self.amd = "human"
                    self.start_verify(t)
            elif typ == "dtmf":
                self.amd = "human"
                self.start_verify(t)
                # Keep the key: it is the first digit of a PIN keyed ahead of the greeting.
                # The silence timer still runs from the end of the greeting.
                if ev["digit"].isdigit():
                    self.keyed = ev["digit"]
                    if len(self.keyed) >= max(1, len(self.p["pin"])):
                        self.pin_attempt(t, self.keyed)
            elif typ == "beep":
                self.early_beep = True
        elif mode == "vm_wait":
            if typ == "beep":
                self.finish_with(t, "voicemail", "voicemail_left", self.p["vm_len"])
        elif mode == "transferring":
            if typ == "transfer":
                if ev["status"] == "answered":
                    self.transferred_to = self.queue
                    self.close(t, "transferred", None)
                else:
                    self.transfer_failed(t)
        elif mode == "input":
            if typ == "user":
                self.user_input(t, ev["text"], ev.get("conf", 1.0))
            elif typ == "dtmf":
                self.key_input(t, ev["digit"])

    def user_input(self, t, text, conf):
        if conf < self.p["min_conf"] or _is_filler(text):
            return  # noise: neither an interrupt nor an answer
        self.barge(t)
        step = self.step
        if step == "verify":
            # A PIN attempt is an utterance with exactly as many digits as the PIN;
            # anything else ("my pin is 12", "hello") is no match and re-prompts.
            d = _digits(text, want=len(self.p["pin"]))
            if d and len(d) == len(self.p["pin"]):
                self.pin_attempt(t, d)
            else:
                self.fail(t)
        elif step == "menu":
            choice = _menu_choice(text)
            if choice:
                self.choose(t, choice)
            else:
                self.fail(t)
        elif step == "anything_else":
            choice = _menu_choice(text)
            if choice:
                self.choose(t, choice)
                return
            yn = _yes_no(text)
            if yn == "yes":
                self.enter("menu")
                self.ask(t, "menu")
            elif yn == "no":
                self.finish_with(t, "goodbye", "completed")
            else:
                self.fail(t)

    def key_input(self, t, digit):
        self.barge(t)
        if self.step == "verify":
            if digit == "*":
                self.keyed = ""
            elif digit == "#":
                if self.keyed:
                    self.pin_attempt(t, self.keyed)
                    return
            else:
                self.keyed += digit
                if len(self.keyed) >= max(1, len(self.p["pin"])):
                    self.pin_attempt(t, self.keyed)
                    return
            self.timer = (_r(t + self.p["no_input"]), "no_input")
        else:
            choice = MENU_KEYS.get(digit)
            if choice:
                self.choose(t, choice)
            else:
                self.fail(t)

    def finish(self, t):
        if self.done:
            return
        self.outcome = "incomplete" if self.connected else "no_answer"
        self.ended_at = None if t is None else _r(t)
        self.hung_up_by = None
        self.done = True
        self.timer = None

    def result(self):
        return {
            "outcome": self.outcome,
            "ended_at": self.ended_at,
            "hung_up_by": self.hung_up_by,
            "amd": self.amd,
            "verified": self.verified,
            "transferred_to": self.transferred_to,
            "steps": list(self.steps),
            "actions": list(self.actions),
            "interrupts": list(self.interrupts),
            "retries": self.retries,
            "errors": list(self.errors),
        }


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    params = {
        "amd_timeout": amd_timeout, "beep_timeout": beep_timeout, "no_input": no_input,
        "max_retries": max_retries, "min_conf": min_conf, "prompt_len": prompt_len,
        "vm_len": vm_len, "transfer_timeout": transfer_timeout, "pin": str(pin),
        "leave_voicemail": leave_voicemail,
    }
    call = _Call(params)
    if lines is None:
        lines = []
    elif isinstance(lines, str):
        lines = lines.splitlines()
    else:
        try:
            lines = list(lines)
        except TypeError:
            lines = []

    ended = False
    last_t = None
    end_t = None
    for lineno, raw in enumerate(lines, 1):
        ev = _parse(raw)
        if ev is None:
            continue
        if isinstance(ev, tuple):
            call.errors.append((lineno, ev[1]))
            continue
        typ = ev["type"]
        t = float(ev["t"])
        if ended:
            call.errors.append((lineno, "after_end"))
            continue
        if last_t is not None and t < last_t:
            call.errors.append((lineno, "out_of_order"))
            continue
        if typ == "end":
            last_t = t
            ended = True
            end_t = t
            call.advance(t, inclusive=True)
            call.finish(t)
            continue
        if typ == "connect":
            if call.connected:
                call.errors.append((lineno, "dup_connect"))
                continue
            last_t = t
            call.connect(t)
            continue
        if not call.connected:
            call.errors.append((lineno, "before_connect"))
            continue
        call.advance(t)
        last_t = t
        if typ == "transfer" and call.mode != "transferring":
            call.errors.append((lineno, "stray_transfer"))
            continue
        call.event(ev)

    if not ended:
        call.finish(last_t)
    elif end_t is not None and not call.done:
        call.finish(end_t)
    return call.result()


def _fmt_t(x):
    return "-" if x is None else "%.3f" % x


def summary(result: dict) -> str:
    outcome = result.get("outcome") or "-"
    if result.get("transferred_to"):
        outcome += " -> " + result["transferred_to"]
    verified = result.get("verified")
    vtxt = "yes" if verified is True else "no" if verified is False else "-"
    errors = result.get("errors") or []
    out = [
        "CALL SUMMARY",
        "outcome: " + outcome,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            result.get("amd") or "-", vtxt, result.get("retries") or 0,
            len(result.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (_fmt_t(result.get("ended_at")), result.get("hung_up_by") or "-"),
    ]
    actions = result.get("actions") or []
    # The t column is 6 wide as in the spec's layout, wider when a time needs it.
    w = max([6] + [len("%.3f" % a.get("t", 0.0)) for a in actions])
    out.append("%*s  %-8s  %s" % (w, "t", "action", "detail"))
    for a in actions:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%*.3f  %-8s  %s" % (w, a.get("t", 0.0), do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for lineno, code in errors:
            out.append("  line %d: %s" % (lineno, code))
    return "\n".join(out)
