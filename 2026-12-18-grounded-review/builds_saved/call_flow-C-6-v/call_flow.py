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
* Fillers ("uh", "ok", ...) are ignored everywhere. Backchannels ("yeah",
  "right", "sure", ...) and low-confidence speech are ignored while a prompt
  plays and handled as ordinary input (low confidence = no-match) otherwise.
  The first real input during an interruptible prompt is an interrupt and
  stops the prompt. Low-confidence speech during detection is not taken as
  a sign of a human.
* A spoken PIN is the first run of consecutive digit words of PIN length;
  "oh"/"to"/"for" count as digits only inside a run with a real digit.
  Menu numbers ("one", "3") count only as a short answer or after "option" /
  "press"; named choices win; a choice right after "not"/"don't" is skipped.
* A failed transfer falls back to ``front_desk`` at once (no prompt) unless
  the failed target already was ``front_desk``; then ``transfer_failed`` is
  said and the agent hangs up. No status within ``transfer_timeout`` counts
  as a failure.
* After the hours prompt the step is ``anything_else``: a menu choice
  routes (a choice other than hours wins, even after "no"); "no"/"bye" or
  silence -> goodbye (``completed``); "yes" replays the menu; anything else is
  a no-match (``retry_menu``). The menu / hours / anything-else loop shares
  one retry count, so it ends in a hand-off.
* ``retries`` counts silence / no-match re-prompts only (the ones that lead
  to the ``max_retries`` hand-off), not ``retry_verify`` after a wrong PIN.
* Error checks run: bad_json, bad_t, bad_type, bad_field, after_end,
  out_of_order, before_connect, dup_connect, stray_transfer. Every
  well-formed in-order line moves the log clock, accepted or not.
"""

import json
import math
import re

_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
_AMD = {"human", "machine", "unknown"}
_TSTATUS = {"answered", "busy", "no_answer", "failed"}
_DIGITS = set("0123456789*#ABCD")

_FILLERS = {"uh", "um", "uhm", "umm", "uhh", "er", "erm", "ah", "hmm", "hm",
            "mm", "mmm", "mhm", "ok", "okay", "huh"}
# Backchannels: like fillers they never interrupt a playing prompt, but when
# no prompt plays they are handled as ordinary speech.
_BACKCHANNEL = {"yeah", "yes", "yep", "yup", "right", "sure", "alright",
                "uh-huh", "mm-hmm"}
# Digit words. "Weak" ones are also common non-digit words ("oh" as a filler,
# "to", "for"); they count only inside a run that holds a real digit.
_STRONG_DIGITS = {"zero": "0", "one": "1", "two": "2", "three": "3",
                  "four": "4", "five": "5", "six": "6", "seven": "7",
                  "eight": "8", "nine": "9"}
_WEAK_DIGITS = {"oh": "0", "o": "0", "won": "1", "to": "2", "too": "2",
                "for": "4", "fore": "4", "ate": "8"}
_INTENT_WORDS = {
    "billing": "billing", "bill": "billing", "bills": "billing",
    "payment": "billing", "payments": "billing", "pay": "billing",
    "invoice": "billing", "charge": "billing", "charges": "billing",
    "cancel": "cancel", "cancellation": "cancel", "cancelling": "cancel",
    "canceling": "cancel", "cancelled": "cancel", "canceled": "cancel",
    "hours": "hours", "hour": "hours",
    "agent": "agent", "representative": "agent", "operator": "agent",
    "human": "agent", "person": "agent", "someone": "agent",
}
# open/close words mean hours ("when do you close?") unless the caller talks
# about an account ("close my account" = cancel; "open an account" = none).
_OPEN_WORDS = {"open", "opening", "opens"}
_CLOSE_WORDS = {"close", "closing", "closes", "closed", "terminate", "end"}
_ACCOUNT_WORDS = {"account", "accounts", "subscription", "membership",
                  "service", "plan", "contract"}
# Menu numbers count only as a short answer ("two", "option 3", "press 1").
_NUM_INTENT = {"1": "billing", "one": "billing", "2": "cancel",
               "two": "cancel", "3": "hours", "three": "hours",
               "0": "agent", "zero": "agent"}
_NUM_LEADS = {"option", "press", "number", "pressed", "choose", "pick"}
_NEGATORS = {"not", "don't", "dont", "never", "without", "isn't", "isnt"}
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


def _is_backchannel(text):
    ws = re.findall(r"[a-z0-9'-]+", text.lower())
    return all(w in _FILLERS or w in _BACKCHANNEL for w in ws)


def _spoken_digits(text, n=4):
    """Digits a caller spoke, as one string ('' if none).

    Consecutive digit tokens form runs; a run with no real digit (only weak
    words like "oh", "to") is ignored. A run longer than ``n`` loses weak
    words at its ends. The first run of exactly ``n`` digits is the answer;
    otherwise all runs joined (a wrong PIN).
    """
    runs, cur = [], []

    def flush():
        if cur and any(k == "s" for k, _ in cur):
            runs.append(list(cur))
        cur.clear()

    for w in _words(text):
        if w.isdigit():
            cur.append(("s", w))
        elif w in _STRONG_DIGITS:
            cur.append(("s", _STRONG_DIGITS[w]))
        elif w in _WEAK_DIGITS:
            cur.append(("w", _WEAK_DIGITS[w]))
        else:
            flush()
    flush()

    def joined(run):
        return "".join(v for _, v in run)

    out = []
    for run in runs:
        while len(joined(run)) > n and run[0][0] == "w":
            run = run[1:]
        while len(joined(run)) > n and run[-1][0] == "w":
            run = run[:-1]
        out.append(joined(run))
    for d in out:
        if len(d) == n:
            return d
    return "".join(out)


def _intents(text):
    """Menu choices named in the text, in order, skipping negated ones."""
    ws = _words(text)
    wset = set(ws)
    account = bool(wset & _ACCOUNT_WORDS)
    found = []
    for i, w in enumerate(ws):
        if w in _INTENT_WORDS:
            it = _INTENT_WORDS[w]
        elif w in _CLOSE_WORDS:
            it = "cancel" if account else ("hours" if w != "end"
                                           and w != "terminate" else None)
        elif w in _OPEN_WORDS:
            it = None if account else "hours"
        else:
            it = None
        if it is None:
            continue
        if any(p in _NEGATORS for p in ws[max(0, i - 3):i]):
            continue
        found.append(it)
    if found:
        return found
    short = len([w for w in ws if w not in _FILLERS]) <= 3
    for i, w in enumerate(ws):
        if w in _NUM_INTENT and (short or (i > 0 and ws[i - 1] in _NUM_LEADS)):
            if any(p in _NEGATORS for p in ws[max(0, i - 3):i]):
                continue
            found.append(_NUM_INTENT[w])
    return found


def _intent(text):
    found = _intents(text)
    return found[0] if found else None


def _num_ok(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(float(x))
    except (OverflowError, ValueError):
        return False  # e.g. a 400-digit JSON integer


def _valid_t(t):
    return _num_ok(t) and float(t) >= 0


def _field_ok(ev):
    typ = ev["type"]
    if typ == "amd":
        return isinstance(ev.get("result"), str) and ev["result"] in _AMD
    if typ == "user":
        if not isinstance(ev.get("text"), str):
            return False
        if "conf" in ev:
            c = ev["conf"]
            if not _num_ok(c) or float(c) < 0 or float(c) > 1:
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

    def _menu(self, t, prompt="menu", reset=True):
        # The retry count resets only when the menu is first offered after
        # verification; the menu / hours / anything-else loop shares it, so
        # a caller who never gives a clear answer is handed off.
        self._set_step("menu")
        if prompt == "menu" and reset:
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
                self._goodbye(d, "completed")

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
                if typ == "user" and float(ev.get("conf", 1.0)) < self.min_conf:
                    return  # low-confidence speech is not a sign of a human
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
            conf = float(ev.get("conf", 1.0))
            if _is_filler(text):
                return
            low = conf < self.min_conf
            if playing and (low or _is_backchannel(text)):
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
            digits = _spoken_digits(text, len(self.pin))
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
            found = _intents(text)
            # The caller just heard the hours; another choice wins over it.
            intent = next((i for i in found if i != "hours"),
                          found[0] if found else None)
            says_no = bool(ws & _NO_WORDS) and not (ws & _YES_WORDS)
            if intent and not (intent == "hours" and says_no):
                self._route(t, intent)
            elif says_no:
                self.timer = None
                self._goodbye(t, "completed")
            elif ws & _YES_WORDS:
                self._menu(t, reset=False)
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

    last_t = None      # latest time of any well-formed, in-order line
    last_ok_t = None   # latest time of an accepted event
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
        if seen_end:
            errors.append((n, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        last_t = t  # every well-formed, in-order line moves the log clock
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
                continue
        last_ok_t = t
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
        stop = end_t if end_t is not None else last_ok_t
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
    acts = r.get("actions") or []
    # The t column is 6 wide as in the brief; it widens for every row once a
    # time needs more room (>= 100 s), so the columns stay aligned.
    w = max([6] + [len("%.3f" % (a.get("t") or 0.0)) for a in acts])
    out.append("%*s  %-8s  %s" % (w, "t", "action", "detail"))
    for a in acts:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%*.3f  %-8s  %s" % (w, a.get("t") or 0.0, do, detail))
                   .rstrip())
    out.append("errors:")
    for ln, code in r.get("errors") or []:
        out.append("  line %d: %s" % (ln, code))
    return "\n".join(out)
