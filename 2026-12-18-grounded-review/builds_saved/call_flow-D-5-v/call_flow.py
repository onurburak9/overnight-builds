"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` feeds the events, in order, to a small state machine
with timers and returns what the agent did and how the call ended.
``summary(result)`` renders that result as text.

Timing rules used throughout:
* A timer whose deadline falls strictly before an event's ``t`` fires first;
  an event at exactly the deadline wins (``up to amd_timeout`` is inclusive).
  The ``end`` event fires timers due at or before its ``t``.
* Prompts last ``prompt_len`` (the voicemail lasts ``vm_len``). The agent
  answers a barge-in at the caller's time; a transfer starts when the
  ``transfer_notice`` prompt finishes; the agent hangs up when its final
  prompt (``goodbye``, ``transfer_failed``, ``voicemail``) finishes.
* Once the agent has committed to ending (its final prompt is playing), the
  outcome is fixed; the hang-up is completed even if the log ends first.
"""

import json
import math
import re

TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

WRONG_PIN_LIMIT = 3

FILLERS = {
    "uh", "um", "umm", "uhm", "uhh", "hmm", "hm", "mm", "mhm", "ok", "okay",
    "oh", "ah", "er", "erm",
}
NUM_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
INTENT_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "invoice"},
    "cancel": {"cancel", "cancellation", "cancelling", "canceling", "cancelled"},
    "hours": {"hours", "hour", "open", "opening"},
    "agent": {"agent", "representative", "operator", "person", "human"},
}
KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done"}
NO_PHRASES = ("that's all", "thats all", "that is all")
RETRY_PROMPT = {"verify": "retry_verify", "menu": "retry_menu",
                "anything_else": "retry_menu"}


def _r(x):
    return round(float(x), 9)


def _tokens(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _is_filler(text):
    toks = _tokens(text)
    return all(tok in FILLERS for tok in toks)  # also True for no words at all


def _digits(text):
    out = []
    for tok in _tokens(text):
        if tok.isdigit():
            out.append(tok)
        elif tok in NUM_WORDS:
            out.append(NUM_WORDS[tok])
    return "".join(out)


def _intent(text):
    """Earliest menu intent named in the text, or None."""
    toks = _tokens(text)
    if len(toks) == 1:
        word = toks[0]
        key = NUM_WORDS.get(word, word)
        if key in KEYS:
            return KEYS[key]
    for tok in toks:
        for intent, words in INTENT_WORDS.items():
            if tok in words:
                return intent
    return None


def _valid_number(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # int too large for a float
        return False


def _check_fields(ev):
    typ = ev["type"]
    if typ == "amd":
        return ev.get("result") in AMD_RESULTS
    if typ == "user":
        if not isinstance(ev.get("text"), str):
            return False
        if "conf" in ev:
            c = ev["conf"]
            if not _valid_number(c) or c < 0 or c > 1:
                return False
        return True
    if typ == "dtmf":
        d = ev.get("digit")
        return isinstance(d, str) and len(d) == 1 and d in DTMF_DIGITS
    if typ == "transfer":
        return ev.get("status") in TRANSFER_STATUSES
    return True


class _Call:
    def __init__(self, p):
        self.p = p
        self.step = None
        self.steps = []
        self.actions = []
        self.interrupts = []
        self.retries = 0
        self.amd = None
        self.verified = False
        self.transferred_to = None
        self.outcome = None
        self.committed = None
        self.done = False
        self.ended_at = None
        self.hung_up_by = None
        self.phase = None  # detect, vm_wait, listen, notice, xfer, closing, done
        self.timer = None  # (deadline, kind)
        self.prompt = None
        self.prompt_end = None
        self.step_retries = 0
        self.wrong_pins = 0
        self.buf = ""
        self.target = None
        self.fallback_tried = False

    # ----- bookkeeping -------------------------------------------------
    def _set_step(self, step):
        if step != self.step:
            self.step = step
            self.steps.append(step)
            self.step_retries = 0
            self.buf = ""

    def _say(self, t, prompt, length=None):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = _r(t + (self.p["prompt_len"] if length is None else length))

    def _listen(self, t, prompt):
        self._say(t, prompt)
        self.phase = "listen"
        self.timer = (_r(self.prompt_end + self.p["no_input"]), "no_input")

    def _finish(self, t, outcome, by):
        self.done = True
        self.phase = "done"
        self.timer = None
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by

    def _agent_hangup(self, t):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self._finish(t, self.committed, "agent")

    def _close(self, t, prompt, outcome, length=None):
        self._say(t, prompt, length)
        self.phase = "closing"
        self.committed = outcome
        self.timer = (self.prompt_end, "hangup")

    # ----- timers ------------------------------------------------------
    def advance(self, t, inclusive=False):
        while self.timer is not None and (
                self.timer[0] < t or (inclusive and self.timer[0] <= t)):
            deadline, kind = self.timer
            self.timer = None
            self._fire(deadline, kind)

    def flush(self):
        """At the end of the log, complete an agent hang-up already committed."""
        if self.timer is not None and self.timer[1] == "hangup":
            deadline, _ = self.timer
            self.timer = None
            self._agent_hangup(deadline)

    def _fire(self, t, kind):
        if kind == "amd":
            self.amd = "unknown"
            self._human(t)
        elif kind == "beep":
            self._close(t, "voicemail", "voicemail_left", self.p["vm_len"])
        elif kind == "no_input":
            self._no_match(t)
        elif kind == "notice_done":
            self._do_transfer(t, self.target)
        elif kind == "xfer_timeout":
            self._transfer_result(t, "no_answer")
        elif kind == "hangup":
            self._agent_hangup(t)

    # ----- flow --------------------------------------------------------
    def connect(self, t):
        self._set_step("detect")
        self.phase = "detect"
        self.timer = (_r(t + self.p["amd_timeout"]), "amd")

    def _human(self, t):
        self._set_step("verify")
        self._listen(t, "greet_verify")

    def _barge(self, t):
        if self.prompt_end is not None and t < self.prompt_end:
            self.interrupts.append({"t": _r(t), "prompt": self.prompt})
            self.prompt_end = _r(t)

    def _retry_or_handoff(self, t):
        if self.step_retries < self.p["max_retries"]:
            self.step_retries += 1
            self.retries += 1
            self._listen(t, RETRY_PROMPT[self.step])
        else:
            self._handoff(t, "front_desk")

    def _no_match(self, t):
        if self.step == "verify" and self.buf:
            self._pin_attempt(t, self.buf)
            return
        self.buf = ""
        self._retry_or_handoff(t)

    def _pin_attempt(self, t, digits):
        self.buf = ""
        if digits == self.p["pin"]:
            self.verified = True
            self._set_step("menu")
            self._listen(t, "menu")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= WRONG_PIN_LIMIT:
            self._close(t, "goodbye", "verify_failed")
        else:
            self.retries += 1
            self._listen(t, "retry_verify")

    def _choose(self, t, intent):
        if intent == "hours":
            self._set_step("anything_else")
            self._listen(t, "hours")
        else:
            self._handoff(t, QUEUES[intent])

    def _handoff(self, t, target):
        self._set_step("transfer")
        self.target = target
        self.fallback_tried = target == "front_desk"
        self._say(t, "transfer_notice")
        self.phase = "notice"
        self.timer = (self.prompt_end, "notice_done")

    def _do_transfer(self, t, target):
        self.target = target
        self.actions.append({"t": _r(t), "do": "transfer", "to": target})
        self.phase = "xfer"
        self.timer = (_r(t + self.p["transfer_timeout"]), "xfer_timeout")

    def _transfer_result(self, t, status):
        self.timer = None
        if status == "answered":
            self.transferred_to = self.target
            self._finish(t, "transferred", None)
        elif not self.fallback_tried:
            self.fallback_tried = True
            self._do_transfer(t, "front_desk")
        else:
            self._close(t, "transfer_failed", "transfer_failed")

    # ----- events ------------------------------------------------------
    def awaiting_transfer(self):
        return self.phase == "xfer"

    def on_amd(self, t, result):
        if self.phase != "detect":
            return
        self.amd = result
        if result == "machine":
            self._set_step("vm")
            if self.p["leave_voicemail"]:
                self.phase = "vm_wait"
                self.timer = (_r(t + self.p["beep_timeout"]), "beep")
            else:
                self.committed = "voicemail_skipped"
                self._agent_hangup(t)
        else:
            self._human(t)

    def on_beep(self, t):
        if self.phase == "vm_wait":
            self.timer = None
            self._close(t, "voicemail", "voicemail_left", self.p["vm_len"])

    def on_user(self, t, text, conf):
        if conf < self.p["min_conf"] or not _tokens(text):
            return
        if self.phase == "detect":
            self.amd = "human"
            self._human(t)
            return
        if self.phase != "listen" or _is_filler(text):
            return
        self._barge(t)
        if self.step == "verify":
            digits = _digits(text)
            if digits:
                self._pin_attempt(t, digits)
            else:
                self._no_match(t)
        elif self.step == "menu":
            intent = _intent(text)
            if intent:
                self._choose(t, intent)
            else:
                self._no_match(t)
        elif self.step == "anything_else":
            intent = _intent(text)
            toks = set(_tokens(text))
            low = text.lower()
            if intent:
                self._choose(t, intent)
            elif toks & NO_WORDS or any(ph in low for ph in NO_PHRASES):
                self._close(t, "goodbye", "completed")
            elif toks & YES_WORDS:
                self._set_step("menu")
                self._listen(t, "menu")
            else:
                self._no_match(t)

    def on_dtmf(self, t, digit):
        if self.phase == "detect":
            self.amd = "human"
            self._human(t)
            return
        if self.phase != "listen":
            return
        self._barge(t)
        if self.step == "verify":
            if digit == "*":
                self.buf = ""
                self.timer = (_r(t + self.p["no_input"]), "no_input")
            elif digit == "#":
                if self.buf:
                    self._pin_attempt(t, self.buf)
                else:
                    self._no_match(t)
            else:
                self.buf += digit
                if len(self.buf) >= 4:
                    self._pin_attempt(t, self.buf)
                else:
                    self.timer = (_r(t + self.p["no_input"]), "no_input")
        else:
            intent = KEYS.get(digit)
            if intent:
                self._choose(t, intent)
            else:
                self._no_match(t)

    def on_transfer(self, t, status):
        if self.phase == "xfer":
            self._transfer_result(t, status)

    def on_hangup(self, t):
        if self.phase in (None, "done"):
            return
        self._finish(t, self.committed or "abandoned", "caller")


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2,
             min_conf=0.6, prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0,
             pin="1234", leave_voicemail=True) -> dict:
    params = {
        "amd_timeout": amd_timeout, "beep_timeout": beep_timeout,
        "no_input": no_input, "max_retries": max_retries, "min_conf": min_conf,
        "prompt_len": prompt_len, "vm_len": vm_len,
        "transfer_timeout": transfer_timeout, "pin": str(pin),
        "leave_voicemail": leave_voicemail,
    }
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

    call = _Call(params)
    errors = []
    last_t = None
    connected = False
    end_t = None

    for n, raw in enumerate(lines, 1):
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        if not isinstance(raw, str):
            errors.append((n, "bad_json"))
            continue
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        try:
            ev = json.loads(s)
        except (ValueError, RecursionError):
            errors.append((n, "bad_json"))
            continue
        if not isinstance(ev, dict):
            errors.append((n, "bad_json"))
            continue
        t = ev.get("t")
        if not _valid_number(t) or t < 0:
            errors.append((n, "bad_t"))
            continue
        t = float(t)
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in TYPES:
            errors.append((n, "bad_type"))
            continue
        if not _check_fields(ev):
            errors.append((n, "bad_field"))
            continue
        if end_t is not None:
            errors.append((n, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        if not connected and typ not in ("connect", "end"):
            errors.append((n, "before_connect"))
            continue
        if typ == "connect" and connected:
            errors.append((n, "dup_connect"))
            continue
        last_t = t

        if typ == "end":
            end_t = t
            if connected:
                call.advance(t, inclusive=True)
            continue

        call.advance(t)
        if typ == "transfer" and not call.awaiting_transfer():
            errors.append((n, "stray_transfer"))
            continue

        if typ == "connect":
            connected = True
            call.connect(t)
        elif typ == "amd":
            call.on_amd(t, ev["result"])
        elif typ == "beep":
            call.on_beep(t)
        elif typ == "user":
            conf = ev.get("conf", 1.0)
            call.on_user(t, ev["text"], conf)
        elif typ == "dtmf":
            call.on_dtmf(t, ev["digit"])
        elif typ == "transfer":
            call.on_transfer(t, ev["status"])
        elif typ == "hangup":
            call.on_hangup(t)

    if connected:
        call.flush()

    if not connected:
        outcome, ended_at, by = "no_answer", end_t, None
    elif call.done:
        outcome, ended_at, by = call.outcome, call.ended_at, call.hung_up_by
    else:
        outcome = "incomplete"
        ended_at = end_t if end_t is not None else last_t
        by = None

    return {
        "outcome": outcome,
        "ended_at": None if ended_at is None else _r(ended_at),
        "hung_up_by": by,
        "amd": call.amd,
        "verified": call.verified,
        "transferred_to": call.transferred_to if outcome == "transferred" else None,
        "steps": list(call.steps),
        "actions": list(call.actions),
        "interrupts": list(call.interrupts),
        "retries": call.retries,
        "errors": errors,
    }


def _fmt_t(t):
    try:
        return "%.3f" % float(t)
    except (TypeError, ValueError):
        return "-"


def summary(result: dict) -> str:
    r = result or {}
    outcome = r.get("outcome") or "-"
    line = "outcome: %s" % outcome
    if r.get("transferred_to"):
        line += " -> %s" % r["transferred_to"]
    interrupts = r.get("interrupts") or []
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        line,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            r.get("amd") or "-",
            "yes" if r.get("verified") else "no",
            r.get("retries", 0) or 0,
            len(interrupts) if isinstance(interrupts, (list, tuple)) else int(interrupts),
            len(errors),
        ),
        "ended: %s  by: %s" % (
            "-" if r.get("ended_at") is None else _fmt_t(r.get("ended_at")),
            r.get("hung_up_by") or "-",
        ),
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
        out.append(("%6s  %-8s  %s" % (_fmt_t(a.get("t")), do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for item in errors:
            ln, code = item[0], item[1]
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
