"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a short text report.

Decisions the brief leaves open (kept consistent throughout):

* Time only moves with the log. Before an event at time ``t`` is applied,
  pending timers fire: the agent's own scheduled actions (end of a notice,
  goodbye or voicemail) fire when their time is ``<= t``; waits on the other
  side (AMD, beep, no-input, transfer status) time out only when ``< t``, so
  an answer that arrives exactly at the limit still counts. At ``end`` every
  timer due ``<= t`` fires. If the call is still open after that, the outcome
  is ``incomplete``.
* AMD ``unknown`` or an AMD timeout is handled as a human (``amd`` =
  ``"unknown"``). A user or DTMF event during detection means human.
* Wrong PINs (digits that do not match) are counted apart from re-prompts:
  the 1st and 2nd get ``retry_verify``, the 3rd ends the call (goodbye,
  ``verify_failed``). Silence / no digits / low confidence are re-prompts and
  count toward ``max_retries`` (per step); one more failure after
  ``max_retries`` re-prompts hands off to ``front_desk``.
* Fillers ("uh", "ok", ...) are ignored everywhere. Low-confidence speech is
  ignored while a prompt plays and is a no-match otherwise. The first real
  input during an interruptible prompt is an interrupt and stops the prompt.
* A failed transfer falls back to ``front_desk`` at once (no prompt) unless
  the failed target already was ``front_desk``; then ``transfer_failed`` is
  said and the agent hangs up. No status within ``transfer_timeout`` counts
  as a failure.
* After the hours prompt the step is ``anything_else``: "no"/"bye" ->
  goodbye (``completed``); a menu choice routes; silence or no match is a
  re-prompt like any other (``retry_menu``, counted in ``retries``; after
  ``max_retries`` re-prompts, hand off to ``front_desk``).
"""

import json
import math
import re

_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
_AMD = {"human", "machine", "unknown"}
_TSTATUS = {"answered", "busy", "no_answer", "failed"}
_DIGITS = set("0123456789*#")

_FILLERS = {"uh", "um", "uhm", "umm", "uhh", "er", "erm", "ah", "hmm", "hm",
            "mm", "mmm", "mhm", "ok", "okay", "huh"}
_NUM_WORDS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2",
              "three": "3", "four": "4", "five": "5", "six": "6",
              "seven": "7", "eight": "8", "nine": "9"}
_INTENT_WORDS = {
    "billing": "billing", "bill": "billing", "bills": "billing",
    "payment": "billing", "payments": "billing", "pay": "billing",
    "invoice": "billing",
    "cancel": "cancel", "cancellation": "cancel", "cancelling": "cancel",
    "canceling": "cancel", "cancelled": "cancel", "canceled": "cancel",
    "hours": "hours", "hour": "hours", "open": "hours", "opening": "hours",
    "close": "hours", "closing": "hours",
    "agent": "agent", "representative": "agent", "operator": "agent",
    "human": "agent", "person": "agent", "someone": "agent",
    "1": "billing", "2": "cancel", "3": "hours", "0": "agent",
    "one": "billing", "two": "cancel", "three": "hours", "zero": "agent",
}
_DTMF_INTENT = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
_QUEUE = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
_NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done",
             "thats", "that's"}
_YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please"}
_INTERRUPTIBLE = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}
_INPUT_STEPS = {"verify", "menu", "anything_else"}


def _r(x):
    return round(float(x), 6)


def _words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _is_filler(text):
    ws = _words(text)
    return all(w in _FILLERS for w in ws)  # empty text counts as filler


def _spoken_digits(text):
    out = []
    for w in _words(text):
        if w.isdigit():
            out.append(w)
        elif w in _NUM_WORDS:
            out.append(_NUM_WORDS[w])
    return "".join(out)


def _intent(text):
    for w in _words(text):
        if w in _INTENT_WORDS:
            return _INTENT_WORDS[w]
    return None


def _valid_t(t):
    if isinstance(t, bool) or not isinstance(t, (int, float)):
        return False
    try:
        return math.isfinite(float(t)) and t >= 0
    except OverflowError:  # int too large for a float
        return False


def _field_ok(ev):
    typ = ev["type"]
    if typ == "amd":
        return isinstance(ev.get("result"), str) and ev["result"] in _AMD
    if typ == "user":
        if not isinstance(ev.get("text"), str):
            return False
        if "conf" in ev:
            c = ev["conf"]
            if isinstance(c, bool) or not isinstance(c, (int, float)):
                return False
            try:
                if not math.isfinite(float(c)) or c < 0 or c > 1:
                    return False
            except OverflowError:  # int too large for a float
                return False
        return True
    if typ == "dtmf":
        d = ev.get("digit")
        return isinstance(d, str) and len(d) == 1 and d in _DIGITS
    if typ == "transfer":
        return isinstance(ev.get("status"), str) and ev["status"] in _TSTATUS
    return True


class _Call:
    def __init__(self, amd_timeout, beep_timeout, no_input, max_retries,
                 min_conf, prompt_len, vm_len, transfer_timeout, pin,
                 leave_voicemail):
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

        self.connected = False
        self.done = False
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

        self.step = None
        self.timer = None          # (deadline, kind, agent_owned)
        self.playing = None        # (prompt, end_time)
        self.step_retries = 0
        self.wrong_pins = 0
        self.dtmf_buf = ""
        self.target = None
        self.awaiting_transfer = False
        self.fallback_used = False
        self.pending_outcome = None

    # ---- helpers -------------------------------------------------------
    def _set_step(self, step):
        self.step = step
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def _say(self, t, prompt):
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.playing = (prompt, t + self.prompt_len)

    def _ask(self, t, prompt):
        self._say(t, prompt)
        self.timer = (t + self.prompt_len + self.no_input, "no_input", False)

    def _finish(self, t, outcome, by):
        self.done = True
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.timer = None
        self.playing = None
        self.awaiting_transfer = False

    def _agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self._finish(t, outcome, "agent")

    def _goodbye(self, t, outcome, prompt="goodbye"):
        self._say(t, prompt)
        self.pending_outcome = outcome
        self.timer = (t + self.prompt_len, "hangup", True)

    def _start_transfer(self, t, intent_or_queue):
        self.target = _QUEUE.get(intent_or_queue, intent_or_queue)
        self._set_step("transfer")
        self._say(t, "transfer_notice")
        self.timer = (t + self.prompt_len, "do_transfer", True)

    def _do_transfer(self, t):
        self.actions.append({"t": _r(t), "do": "transfer", "to": self.target})
        self.playing = None
        self.awaiting_transfer = True
        self.timer = (t + self.transfer_timeout, "transfer_wait", False)

    def _transfer_failed(self, t):
        self.awaiting_transfer = False
        self.timer = None
        if self.target != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.target = "front_desk"
            self._do_transfer(t)
        else:
            self._goodbye(t, "transfer_failed", prompt="transfer_failed")

    def _greet(self, t):
        self._set_step("verify")
        self.step_retries = 0
        self.dtmf_buf = ""
        self._ask(t, "greet_verify")

    def _menu(self, t, prompt="menu"):
        self._set_step("menu")
        if prompt == "menu":
            self.step_retries = 0
        self._ask(t, prompt)

    def _fail_input(self, t):
        """Silence or no match in an input step."""
        self.timer = None
        if self.step_retries < self.max_retries:
            self.step_retries += 1
            self.retries += 1
            if self.step == "verify":
                self.dtmf_buf = ""
                self._ask(t, "retry_verify")
            else:
                self._menu(t, "retry_menu")
        else:
            self._start_transfer(t, "front_desk")

    def _check_pin(self, t, digits):
        self.timer = None
        self.dtmf_buf = ""
        if digits == self.pin:
            self.verified = True
            self._menu(t)
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self._goodbye(t, "verify_failed")
        else:
            self._ask(t, "retry_verify")

    def _route(self, t, intent):
        self.timer = None
        if intent == "hours":
            self._set_step("anything_else")
            self.step_retries = 0  # retries are counted per step
            self._ask(t, "hours")
        else:
            self._start_transfer(t, intent)

    # ---- timers --------------------------------------------------------
    def fire_timers(self, t, inclusive_all=False):
        while self.timer is not None and not self.done:
            deadline, kind, agent = self.timer
            due = deadline <= t if (agent or inclusive_all) else deadline < t
            if not due:
                break
            self.timer = None
            self._fire(deadline, kind)

    def _fire(self, d, kind):
        if kind == "amd":
            self.amd = "unknown"
            self._greet(d)
        elif kind == "beep":
            self._leave_vm(d)
        elif kind == "vm_done":
            self._agent_hangup(d, "voicemail_left")
        elif kind == "hangup":
            self._agent_hangup(d, self.pending_outcome)
        elif kind == "do_transfer":
            self._do_transfer(d)
        elif kind == "transfer_wait":
            self._transfer_failed(d)
        elif kind == "no_input":
            self.playing = None
            if self.step == "verify":
                if self.dtmf_buf:
                    self._check_pin(d, self.dtmf_buf)
                else:
                    self._fail_input(d)
            elif self.step == "menu":
                self._fail_input(d)
            elif self.step == "anything_else":
                self._fail_input(d)

    def _leave_vm(self, t):
        self._set_step("vm")
        self._say(t, "voicemail")
        self.timer = (t + self.vm_len, "vm_done", True)

    # ---- events --------------------------------------------------------
    def _playing_now(self, t):
        if self.playing is None:
            return None
        prompt, end = self.playing
        if t < end and prompt in _INTERRUPTIBLE:
            return prompt
        return None

    def apply(self, ev):
        typ, t = ev["type"], float(ev["t"])
        if typ == "end":
            return
        if typ == "connect":
            self.connected = True
            self._set_step("detect")
            self.timer = (t + self.amd_timeout, "amd", False)
            return
        if self.done:
            return
        if typ == "hangup":
            if self.pending_outcome is not None and self.timer \
                    and self.timer[1] == "hangup":
                self._finish(t, self.pending_outcome, "caller")
            else:
                self._finish(t, "abandoned", "caller")
            return
        if self.step == "detect":
            if typ == "amd":
                self.amd = ev["result"]
                self.timer = None
                if ev["result"] == "machine":
                    if self.leave_voicemail:
                        self._set_step("vm")
                        self.timer = (t + self.beep_timeout, "beep", False)
                    else:
                        self._agent_hangup(t, "voicemail_skipped")
                else:
                    self._greet(t)
            elif typ in ("user", "dtmf"):
                self.amd = "human"
                self.timer = None
                self._greet(t)
            return
        if typ == "beep":
            if self.step == "vm" and self.timer and self.timer[1] == "beep":
                self.timer = None
                self._leave_vm(t)
            return
        if typ == "transfer":
            # stray transfers are filtered out before apply()
            if ev["status"] == "answered":
                self.transferred_to = self.target
                self._finish(t, "transferred", None)
            else:
                self._transfer_failed(t)
            return
        if typ in ("user", "dtmf") and self.step in _INPUT_STEPS:
            if self.timer is not None and self.timer[1] != "no_input":
                return  # e.g. goodbye already scheduled
            self._input(ev, t)

    def _input(self, ev, t):
        playing = self._playing_now(t)
        if ev["type"] == "user":
            text = ev["text"]
            conf = ev.get("conf", 1.0)
            if _is_filler(text):
                return
            low = conf < self.min_conf
            if playing and low:
                return
            if playing:
                self.interrupts.append({"t": _r(t), "prompt": playing})
            self.playing = None
            if low:
                self._fail_input(t)
                return
            self._speech(t, text)
        else:
            if playing:
                self.interrupts.append({"t": _r(t), "prompt": playing})
            self.playing = None
            self._key(t, ev["digit"])

    def _speech(self, t, text):
        if self.step == "verify":
            digits = _spoken_digits(text)
            self.dtmf_buf = ""
            if digits:
                self._check_pin(t, digits)
            else:
                self._fail_input(t)
        elif self.step == "menu":
            intent = _intent(text)
            if intent:
                self._route(t, intent)
            else:
                self._fail_input(t)
        else:  # anything_else
            ws = set(_words(text))
            intent = _intent(text)
            if ws & _NO_WORDS and not (ws & _YES_WORDS):
                self.timer = None
                self._goodbye(t, "completed")
            elif intent and not (ws & {"no", "nope"}):
                self._route(t, intent)
            else:
                self._fail_input(t)

    def _key(self, t, d):
        if self.step == "verify":
            if d == "*":
                self.dtmf_buf = ""
                self.timer = (t + self.no_input, "no_input", False)
            elif d == "#":
                if self.dtmf_buf:
                    self._check_pin(t, self.dtmf_buf)
                else:
                    self._fail_input(t)
            else:
                self.dtmf_buf += d
                if len(self.dtmf_buf) >= len(self.pin):
                    self._check_pin(t, self.dtmf_buf)
                else:
                    self.timer = (t + self.no_input, "no_input", False)
        else:
            intent = _DTMF_INTENT.get(d)
            if intent:
                self._route(t, intent)
            else:
                self._fail_input(t)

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


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0,
             max_retries=2, min_conf=0.6, prompt_len=2.0, vm_len=12.0,
             transfer_timeout=20.0, pin="1234", leave_voicemail=True) -> dict:
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    errors = []
    if lines is None:
        lines = []
    elif isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()

    last_t = None
    end_t = None
    seen_end = False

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
        if "t" not in ev or not _valid_t(ev["t"]):
            errors.append((n, "bad_t"))
            continue
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in _TYPES:
            errors.append((n, "bad_type"))
            continue
        if not _field_ok(ev):
            errors.append((n, "bad_field"))
            continue
        t = float(ev["t"])
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        if seen_end:
            errors.append((n, "after_end"))
            continue
        if typ not in ("connect", "end") and not call.connected:
            errors.append((n, "before_connect"))
            continue
        if typ == "connect" and call.connected:
            errors.append((n, "dup_connect"))
            continue
        if typ == "transfer":
            call.fire_timers(t)
            if not call.awaiting_transfer:
                errors.append((n, "stray_transfer"))
                last_t = t
                continue
        last_t = t
        try:
            if typ == "end":
                seen_end = True
                end_t = t
                call.fire_timers(t, inclusive_all=True)
            else:
                call.fire_timers(t)
                call.apply(ev)
        except Exception:  # never crash on a messy log
            pass

    if not call.done:
        stop = end_t if end_t is not None else last_t
        if not call.connected:
            call._finish(stop if stop is not None else 0.0, "no_answer", None)
            if stop is None:
                call.ended_at = None
        else:
            call._finish(stop, "incomplete", None)
    return call.result(errors)


def _fmt_t(t):
    return "-" if t is None else "%.3f" % t


def summary(result: dict) -> str:
    r = result or {}
    out = ["CALL SUMMARY"]
    line = "outcome: %s" % (r.get("outcome") or "-")
    if r.get("transferred_to"):
        line += " -> %s" % r["transferred_to"]
    out.append(line)
    out.append("amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d"
               % (r.get("amd") or "-", "yes" if r.get("verified") else "no",
                  r.get("retries") or 0, len(r.get("interrupts") or []),
                  len(r.get("errors") or [])))
    out.append("ended: %s  by: %s" % (_fmt_t(r.get("ended_at")),
                                      r.get("hung_up_by") or "-"))
    out.append("%6s  %-8s  %s" % ("t", "action", "detail"))
    for a in r.get("actions") or []:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%6.3f  %-8s  %s" % (a.get("t", 0.0), do, detail)).rstrip())
    out.append("errors:")
    for ln, code in r.get("errors") or []:
        out.append("  line %d: %s" % (ln, code))
    return "\n".join(out)
