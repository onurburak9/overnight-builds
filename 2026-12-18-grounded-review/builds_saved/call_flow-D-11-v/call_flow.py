"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a short text report.

Decisions the brief leaves open (kept consistent throughout):

* Times are seconds. A timer (AMD wait, beep wait, silence, transfer timeout,
  end of a prompt) fires only if its deadline is strictly before the next
  event's time, so an event exactly on a deadline still counts as in time.
  At ``end`` every timer due at or before the end time fires first.
* Prompts that listen: greet_verify, retry_verify, menu, retry_menu, hours.
  Input that arrives before such a prompt has finished is a barge-in: it is
  recorded in ``interrupts`` and cuts the prompt. Fillers ("uh", "ok", ...),
  empty speech and speech with ``conf < min_conf`` never interrupt and are
  ignored while a prompt plays; an utterance made only of fillers
  ("uh, ok") counts as a filler. After the prompt, fillers are still ignored,
  but low-confidence speech counts as a no-match. Input during the other
  prompts (transfer_notice, goodbye, transfer_failed, voicemail) is ignored.
* Silence = ``no_input`` seconds after the prompt ends (or after the last
  keyed PIN digit). Silence or no-match re-prompts (after the hours answer
  the re-prompt is retry_menu); ``max_retries`` is per
  question (PIN, menu); one more failure hands off to ``front_desk``.
  ``retries`` counts these re-prompts only. A wrong PIN re-prompts too
  (retry_verify) but counts toward the three-wrong-PIN limit, not retries.
* AMD: speech or a key before the detector answers means human; ``unknown``
  or no answer within ``amd_timeout`` (amd = "unknown") is handled as human;
  a beep before the detector answers means machine. With no beep within
  ``beep_timeout`` the voicemail is left anyway. With ``leave_voicemail``
  off the agent hangs up as soon as a machine is detected.
* A failed (busy / no_answer / failed / timed out) transfer is retried once
  to ``front_desk`` at once, unless the failed one already was front_desk;
  then the agent says transfer_failed and hangs up.
* Caller hang-up: after the hours answer (anything_else) the call counts as
  completed; during goodbye / transfer_failed the planned outcome stands;
  otherwise the call is abandoned. A log that stops (``end`` or no ``end``)
  while the call is still going is ``incomplete``; a log that never
  connects is ``no_answer``.
"""

import copy
import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_KEYS = "0123456789*#"

LISTENING_PROMPTS = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")

FILLERS = {
    "uh", "um", "umm", "uhh", "er", "erm", "ah", "hmm", "hm", "mm", "mhm",
    "ok", "okay", "uh huh", "uh-huh", "mm hmm",
}

DIGIT_WORDS = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}

MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
MENU_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "pay", "invoice", "charge", "charges"},
    "cancel": {"cancel", "cancellation", "cancelling", "canceling", "cancelled", "canceled"},
    "hours": {"hours", "hour", "open", "opening"},
    "agent": {"agent", "representative", "operator", "person", "human", "someone", "somebody"},
}
SPOKEN_KEYS = {"one": "billing", "two": "cancel", "three": "hours", "zero": "agent"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "menu", "more", "another", "something"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "thanks", "thank", "done", "all"}

FRONT_DESK = "front_desk"


def _is_num(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # int too large for a float
        return False


def _is_filler(norm):
    """True when the utterance is made only of fillers ("uh", "ok", "uh, ok", ...)."""
    words = norm.split()
    if not words:
        return False
    ok = [True] + [False] * len(words)
    for i in range(len(words)):
        if not ok[i]:
            continue
        for j in range(i + 1, len(words) + 1):
            if " ".join(words[i:j]) in FILLERS:
                ok[j] = True
    return ok[-1]


def _words(text):
    return re.findall(r"[a-z]+|\d", text.lower())


def _norm(text):
    return " ".join(re.findall(r"[a-z]+(?:-[a-z]+)?", text.lower()))


def _check_fields(ev):
    kind = ev["type"]
    if kind == "amd":
        return ev.get("result") in AMD_RESULTS
    if kind == "transfer":
        return ev.get("status") in TRANSFER_STATUSES
    if kind == "user":
        if not isinstance(ev.get("text"), str):
            return False
        if "conf" in ev and ev["conf"] is not None:
            conf = ev["conf"]
            return _is_num(conf) and 0.0 <= conf <= 1.0
        return True
    if kind == "dtmf":
        digit = ev.get("digit")
        if isinstance(digit, int) and not isinstance(digit, bool):
            if 0 <= digit <= 9:
                ev["digit"] = str(digit)
                return True
            return False
        return isinstance(digit, str) and len(digit) == 1 and digit in DTMF_KEYS
    return True


class _Call:
    def __init__(self, amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail):
        self.amd_timeout = amd_timeout
        self.beep_timeout = beep_timeout
        self.no_input = no_input
        self.max_retries = max_retries
        self.min_conf = min_conf
        self.prompt_len = prompt_len
        self.vm_len = vm_len
        self.transfer_timeout = transfer_timeout
        self.pin = str(pin)
        self.leave_voicemail = leave_voicemail

        self.phase = "pre"
        self.timer = None          # (deadline, kind)
        self.prompt = None         # prompt currently playing (or last played)
        self.prompt_end = None
        self.step_retries = 0
        self.wrong_pins = 0
        self.keyed = ""
        self.target = None
        self.fallback_tried = False
        self.closing_outcome = None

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

    # ----------------------------------------------------------- helpers
    def _step(self, name):
        if not self.steps or self.steps[-1] != name:
            self.steps.append(name)

    def _say(self, t, prompt, length=None, listen=True):
        length = self.prompt_len if length is None else length
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = t + length
        self.timer = (self.prompt_end + self.no_input, "silence") if listen else None

    def _finish(self, t, outcome, by=None):
        if by == "agent":
            self.actions.append({"t": t, "do": "hangup"})
        self.outcome = outcome
        self.ended_at = t
        self.hung_up_by = by
        self.phase = "done"
        self.timer = None

    def _close(self, t, prompt, outcome):
        self._say(t, prompt, listen=False)
        self.phase = "closing"
        self.closing_outcome = outcome
        self.timer = (self.prompt_end, "hangup")

    # ----------------------------------------------------------- flow
    def _human(self, t):
        self.phase = "verify"
        self.step_retries = 0
        self.keyed = ""
        self._step("verify")
        self._say(t, "greet_verify")

    def _machine(self, t, beep=False):
        self.amd = "machine"
        self._step("vm")
        if not self.leave_voicemail:
            self._finish(t, "voicemail_skipped", "agent")
        elif beep:
            self._voicemail(t)
        else:
            self.phase = "wait_beep"
            self.timer = (t + self.beep_timeout, "beep_timeout")

    def _voicemail(self, t):
        self._say(t, "voicemail", length=self.vm_len, listen=False)
        self.phase = "voicemail"
        self.timer = (self.prompt_end, "vm_done")

    def _menu(self, t, prompt="menu"):
        self.phase = "menu"
        self._step("menu")
        self._say(t, prompt)

    def _handoff(self, t, target):
        self.phase = "notice"
        self._step("transfer")
        self.target = target
        self._say(t, "transfer_notice", listen=False)
        self.timer = (self.prompt_end, "transfer")

    def _transfer(self, t, target):
        self.phase = "transferring"
        self.target = target
        self.actions.append({"t": t, "do": "transfer", "to": target})
        self.timer = (t + self.transfer_timeout, "transfer_timeout")

    def _transfer_failed(self, t):
        if self.target != FRONT_DESK and not self.fallback_tried:
            self.fallback_tried = True
            self._transfer(t, FRONT_DESK)
        else:
            self._close(t, "transfer_failed", "transfer_failed")

    def _no_match(self, t):
        if self.step_retries < self.max_retries:
            self.step_retries += 1
            self.retries += 1
            if self.phase == "verify":
                self._say(t, "retry_verify")
            else:
                self._menu(t, "retry_menu")
        else:
            self._handoff(t, FRONT_DESK)

    def _pin_attempt(self, t, digits):
        self.keyed = ""
        if digits == self.pin:
            self.verified = True
            self.step_retries = 0
            self._menu(t)
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self._close(t, "goodbye", "verify_failed")
        else:
            self._say(t, "retry_verify")

    def _choice(self, t, intent):
        if intent == "hours":
            self.phase = "anything_else"
            self._step("anything_else")
            self._say(t, "hours")
        else:
            self._handoff(t, QUEUES[intent])

    # ----------------------------------------------------------- timers
    def fire_timers(self, until, inclusive):
        while self.timer is not None:
            deadline, kind = self.timer
            if deadline > until or (deadline == until and not inclusive):
                return
            self.timer = None
            self._on_timer(deadline, kind)

    def _on_timer(self, t, kind):
        if kind == "amd_timeout":
            self.amd = "unknown"
            self._human(t)
        elif kind == "beep_timeout":
            self._voicemail(t)
        elif kind == "vm_done":
            self._finish(t, "voicemail_left", "agent")
        elif kind == "hangup":
            self._finish(t, self.closing_outcome, "agent")
        elif kind == "transfer":
            self._transfer(t, self.target)
        elif kind == "transfer_timeout":
            self._transfer_failed(t)
        elif kind == "silence":
            if self.phase == "verify":
                if self.keyed:
                    self._pin_attempt(t, self.keyed)
                else:
                    self._no_match(t)
            elif self.phase == "menu":
                self._no_match(t)
            elif self.phase == "anything_else":
                self._else_no_match(t)

    # ----------------------------------------------------------- events
    def connect(self, t):
        self.phase = "detect"
        self._step("detect")
        self.timer = (t + self.amd_timeout, "amd_timeout")

    def handle(self, ev):
        t = ev["t"]
        kind = ev["type"]
        phase = self.phase
        if phase == "done":
            return
        if kind == "hangup":
            if phase == "anything_else":
                self._finish(t, "completed", "caller")
            elif phase == "closing":
                self._finish(t, self.closing_outcome, "caller")
            else:
                self._finish(t, "abandoned", "caller")
            return
        if kind == "transfer":
            if ev["status"] == "answered":
                self.transferred_to = self.target
                self._finish(t, "transferred")
            else:
                self._transfer_failed(t)
            return
        if phase == "detect":
            if kind == "amd":
                self.timer = None
                self.amd = ev["result"]
                if ev["result"] == "machine":
                    self._machine(t)
                else:
                    self._human(t)
            elif kind in ("user", "dtmf"):
                self.timer = None
                self.amd = "human"
                self._human(t)
            elif kind == "beep":
                self.timer = None
                self._machine(t, beep=True)
            return
        if phase == "wait_beep":
            if kind == "beep":
                self.timer = None
                self._voicemail(t)
            return
        if phase in ("verify", "menu", "anything_else") and kind in ("user", "dtmf"):
            self._input(t, ev)

    def _input(self, t, ev):
        playing = self.prompt in LISTENING_PROMPTS and t < self.prompt_end
        if ev["type"] == "user":
            text = ev["text"]
            conf = ev.get("conf")
            conf = 1.0 if conf is None else conf
            norm = _norm(text)
            if not norm.strip() and not re.search(r"\d", text):
                return
            if _is_filler(norm):
                return
            if conf < self.min_conf:
                if playing:
                    return
                if self.phase == "anything_else":
                    self._else_no_match(t)
                else:
                    self._no_match(t)
                return
        if playing:
            self.interrupts.append({"t": t, "prompt": self.prompt})
            self.prompt_end = t
        if self.phase == "verify":
            self._verify_input(t, ev)
        elif self.phase == "menu":
            intent = self._intent(ev)
            if intent is None:
                self._no_match(t)
            else:
                self._choice(t, intent)
        else:
            self._else_input(t, ev)

    def _verify_input(self, t, ev):
        if ev["type"] == "dtmf":
            key = ev["digit"]
            if key == "*":
                self.keyed = ""
            elif key == "#":
                if self.keyed:
                    self._pin_attempt(t, self.keyed)
                    return
                self._no_match(t)
                return
            else:
                self.keyed += key
                if len(self.keyed) >= len(self.pin):
                    self._pin_attempt(t, self.keyed)
                    return
            self.timer = (t + self.no_input, "silence")
            return
        digits = "".join(DIGIT_WORDS.get(w, w) for w in _words(ev["text"])
                         if w.isdigit() or w in DIGIT_WORDS)
        if digits:
            self._pin_attempt(t, digits)
        else:
            self.keyed = ""
            self._no_match(t)

    def _intent(self, ev):
        if ev["type"] == "dtmf":
            return MENU_KEYS.get(ev["digit"])
        found = set()
        for w in _words(ev["text"]):
            if w in MENU_KEYS:
                found.add(MENU_KEYS[w])
            elif w in SPOKEN_KEYS:
                found.add(SPOKEN_KEYS[w])
            for intent, words in MENU_WORDS.items():
                if w in words:
                    found.add(intent)
        return found.pop() if len(found) == 1 else None

    def _else_no_match(self, t):
        self.phase = "menu"
        self._no_match(t)

    def _else_input(self, t, ev):
        intent = self._intent(ev)
        if intent is not None:
            self._choice(t, intent)
            return
        if ev["type"] == "user":
            words = set(_words(ev["text"]))
            if words & NO_WORDS:
                self._close(t, "goodbye", "completed")
                return
            if words & YES_WORDS:
                self.step_retries = 0
                self._menu(t)
                return
        self._else_no_match(t)

    def end(self, t):
        if self.phase == "done":
            return
        if self.phase == "pre":
            self._finish(t, "no_answer")
        else:
            self._finish(t, "incomplete")

    def result(self, errors):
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
            "errors": list(errors),
        }


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    """Replay one call's event log and return what the agent did."""
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    errors = []
    if lines is None:
        lines = []
    elif isinstance(lines, (str, bytes)):
        lines = lines.splitlines()

    connected = False
    ended = False
    last_t = None

    for number, raw in enumerate(lines, start=1):
        try:
            if isinstance(raw, (bytes, bytearray)):
                raw = raw.decode("utf-8")
            if not isinstance(raw, str):
                raise TypeError
            text = raw.strip()
            if not text or text.startswith("#"):
                continue
            ev = json.loads(text)
        except Exception:
            errors.append((number, "bad_json"))
            continue
        if not isinstance(ev, dict):
            errors.append((number, "bad_json"))
            continue
        if not _is_num(ev.get("t")) or ev["t"] < 0:
            errors.append((number, "bad_t"))
            continue
        kind = ev.get("type")
        if not isinstance(kind, str) or kind not in EVENT_TYPES:
            errors.append((number, "bad_type"))
            continue
        if not _check_fields(ev):
            errors.append((number, "bad_field"))
            continue
        if ended:
            errors.append((number, "after_end"))
            continue
        t = float(ev["t"])
        ev["t"] = t
        if last_t is not None and t < last_t:
            errors.append((number, "out_of_order"))
            continue

        if kind == "end":
            last_t = t
            ended = True
            call.fire_timers(t, inclusive=True)
            call.end(t)
            continue
        if not connected:
            if kind != "connect":
                errors.append((number, "before_connect"))
                continue
            connected = True
            last_t = t
            call.connect(t)
            continue
        if kind == "connect":
            errors.append((number, "dup_connect"))
            continue

        if kind == "transfer":
            # Check against the state the call would be in at time t, without
            # letting a rejected line move the clock.
            probe = copy.deepcopy(call)
            probe.fire_timers(t, inclusive=False)
            if probe.phase != "transferring":
                errors.append((number, "stray_transfer"))
                continue
        last_t = t
        call.fire_timers(t, inclusive=False)
        call.handle(ev)

    if not ended:
        if last_t is not None:
            call.fire_timers(last_t, inclusive=True)
        if call.phase != "done":
            call.end(last_t)
    return call.result(errors)


def _fmt_t(t):
    return "-" if t is None else "%.3f" % t


def summary(result: dict) -> str:
    """Render a run_call result as the CALL SUMMARY text."""
    outcome = result.get("outcome") or "-"
    if result.get("transferred_to"):
        outcome = "%s -> %s" % (outcome, result["transferred_to"])
    errors = result.get("errors") or []
    interrupts = result.get("interrupts") or []
    out = [
        "CALL SUMMARY",
        "outcome: %s" % outcome,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            result.get("amd") or "-",
            "yes" if result.get("verified") else "no",
            result.get("retries") or 0,
            len(interrupts),
            len(errors),
        ),
        "ended: %s  by: %s" % (_fmt_t(result.get("ended_at")), result.get("hung_up_by") or "-"),
        "%6s  %-8s  %s" % ("t", "action", "detail"),
    ]
    for action in result.get("actions") or []:
        do = action.get("do", "")
        if do == "say":
            detail = action.get("prompt", "")
        elif do == "transfer":
            detail = action.get("to", "")
        else:
            detail = ""
        out.append(("%6.3f  %-8s  %s" % (action.get("t", 0.0), do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for number, code in errors:
            out.append("  line %s: %s" % (number, code))
    return "\n".join(out)
