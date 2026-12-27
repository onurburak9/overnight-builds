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
  outcome is fixed if the caller hangs up during that prompt. If the log ends
  before the prompt finishes, the call is ``incomplete``: nothing after
  ``end`` is invented. ``end`` fires timers due strictly before it, plus an
  agent hang-up due exactly at it; no new prompt starts at the instant the
  log ends.
* A transfer result at the very instant the transfer starts belongs to it.
* PIN entry: spoken and keyed digits share one buffer and are scored once it
  holds ``len(pin)`` digits (or on ``#``). A short entry that times out, or is
  followed by other speech, is a no-match, not a wrong PIN. Every re-prompt in
  a step, a wrong PIN included, counts toward ``max_retries`` for that step.
"""

import json
import math
import re

TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#ABCDabcd"  # A-D are real DTMF keys, with no meaning here

WRONG_PIN_LIMIT = 3
MAX_TIMER_FIRES = 100000  # guard against parameters that make timers loop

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
NEGATORS = {"not", "don't", "dont", "never", "without"}
NUMBER_LEADS = {"option", "press", "number", "key", "choice"}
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
    """Digits spoken in the text. "oh"/"o" is a zero when it follows a digit."""
    out = []
    prev_digit = False
    for tok in _tokens(text):
        if tok.isdigit():
            out.append(tok)
            prev_digit = True
        elif tok in NUM_WORDS:
            out.append(NUM_WORDS[tok])
            prev_digit = True
        elif tok in ("oh", "o") and prev_digit:
            out.append("0")
        else:
            prev_digit = False
    return "".join(out)


def _intent(text):
    """The one menu intent named in the text, or None.

    A spoken option number counts alone or after "option"/"press"/... .
    Intent words just after a negator ("don't", "not", ...) are skipped. An
    agent word next to another intent defers to it ("a person for billing").
    Two other intents at once are ambiguous: no match, so the menu re-prompts.
    """
    toks = _tokens(text)
    if len(toks) == 1 or (len(toks) == 2 and toks[0] in NUMBER_LEADS):
        word = toks[-1]
        key = NUM_WORDS.get(word, word)
        if key in KEYS:
            return KEYS[key]
    found = []
    for i, tok in enumerate(toks):
        for intent, words in INTENT_WORDS.items():
            if tok in words:
                if any(prev in NEGATORS for prev in toks[max(0, i - 3):i]):
                    continue
                if intent not in found:
                    found.append(intent)
    if len(found) > 1 and "agent" in found:
        found.remove("agent")
    return found[0] if len(found) == 1 else None


def _valid_number(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # an int too large for a float
        return False


def _parse_int(s):
    # Huge JSON ints would hit Python's int-string limit (a ValueError, i.e.
    # bad_json) or overflow float; read them as infinity so t / conf checks
    # report bad_t / bad_field instead.
    if len(s.lstrip("-")) > 300:
        return float("inf")
    return int(s)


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
        self.early_beep = False
        self.fires = 0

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
    def advance(self, t, inclusive=False, kinds=None):
        """Fire timers due before t (at t too if inclusive; then only the
        timer kinds in ``kinds`` when given)."""
        while self.timer is not None:
            deadline, kind = self.timer
            if not (deadline < t or (inclusive and deadline <= t
                                     and (kinds is None or kind in kinds))):
                break
            self.fires += 1
            if self.fires > MAX_TIMER_FIRES:
                self.timer = None
                break
            self.timer = None
            self._fire(deadline, kind)

    def end(self, t):
        self.advance(t)
        self.advance(t, inclusive=True, kinds=("hangup",))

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
        self.buf = ""  # a partial PIN entry is dropped, not scored
        self._retry_or_handoff(t)

    def _pin_digits(self, t, digits):
        self.buf += digits
        if len(self.buf) >= len(self.p["pin"]):
            self._pin_attempt(t, self.buf)
        else:
            self.timer = (_r(t + self.p["no_input"]), "no_input")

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
            self._retry_or_handoff(t)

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
            if self.p["leave_voicemail"] and self.early_beep:
                self._close(t, "voicemail", "voicemail_left", self.p["vm_len"])
            elif self.p["leave_voicemail"]:
                self.phase = "vm_wait"
                self.timer = (_r(t + self.p["beep_timeout"]), "beep")
            else:
                self.committed = "voicemail_skipped"
                self._agent_hangup(t)
        else:
            self._human(t)

    def on_beep(self, t):
        if self.phase == "detect":
            self.early_beep = True  # used if the detector then says machine
        elif self.phase == "vm_wait":
            self.timer = None
            self._close(t, "voicemail", "voicemail_left", self.p["vm_len"])

    def on_user(self, t, text, conf):
        if not _tokens(text):
            return
        if conf < self.p["min_conf"]:
            # Never interrupts; once the prompt has finished it is a no-match.
            if (self.phase == "listen" and self.prompt_end is not None
                    and t >= self.prompt_end):
                self._no_match(t)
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
                self._pin_digits(t, digits)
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
                if self.buf:  # an explicit submit is a PIN attempt
                    self._pin_attempt(t, self.buf)
                else:
                    self._no_match(t)
            elif digit.isdigit():
                self._pin_digits(t, digit)
            else:  # A-D
                self._no_match(t)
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
        outcome = self.committed
        if outcome is None:
            # Hanging up after the hours were given is a served call.
            outcome = "completed" if self.step == "anything_else" else "abandoned"
        self._finish(t, outcome, "caller")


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
            ev = json.loads(s, parse_int=_parse_int)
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
                call.end(t)
            continue

        call.advance(t)
        if typ == "transfer":
            # A result at the instant the transfer starts belongs to it.
            call.advance(t, inclusive=True, kinds=("notice_done",))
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


def _count(x):
    if isinstance(x, (list, tuple, dict, set)):
        return len(x)
    try:
        return int(x)
    except (TypeError, ValueError, OverflowError):
        return 0


def summary(result: dict) -> str:
    r = result if isinstance(result, dict) else {}
    outcome = r.get("outcome") or "-"
    line = "outcome: %s" % outcome
    if r.get("transferred_to"):
        line += " -> %s" % r["transferred_to"]
    errors = r.get("errors") or []
    if not isinstance(errors, (list, tuple)):
        errors = []
    actions = r.get("actions") or []
    if not isinstance(actions, (list, tuple)):
        actions = []
    actions = [a for a in actions if isinstance(a, dict)]
    times = [_fmt_t(a.get("t")) for a in actions]
    width = max([6] + [len(x) for x in times])  # keep the t column aligned
    out = [
        "CALL SUMMARY",
        line,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            r.get("amd") or "-",
            "yes" if r.get("verified") else "no",
            r.get("retries", 0) or 0,
            _count(r.get("interrupts") or []),
            len(errors),
        ),
        "ended: %s  by: %s" % (
            "-" if r.get("ended_at") is None else _fmt_t(r.get("ended_at")),
            r.get("hung_up_by") or "-",
        ),
        "%*s  action    detail" % (width, "t"),
    ]
    for a, tt in zip(actions, times):
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%*s  %-8s  %s" % (width, tt, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for item in errors:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                ln, code = item[0], item[1]
            else:
                ln, code = "?", item
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
