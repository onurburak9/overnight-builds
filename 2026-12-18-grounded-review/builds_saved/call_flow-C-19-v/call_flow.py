"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a fixed-layout text report.

Timing rules (decisions where the brief is silent):
* "Wait" timers (amd_timeout, beep_timeout, no_input, transfer_timeout) lose a
  tie: an event at exactly the deadline still counts.
* "Duration" timers (a prompt or voicemail finishing) win a tie: speech at
  exactly the end of a prompt is not an interruption.
"""

import json
import math
import re

_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
_AMD_RESULTS = {"human", "machine", "unknown"}
_TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}
_DTMF_KEYS = set("0123456789*#")

_FILLERS = {"uh", "um", "umm", "uhh", "ok", "okay", "hmm", "mm"}
_UNITS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
          "seven": "7", "eight": "8", "nine": "9"}
_TEENS = {"ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
          "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19"}
_TENS = {"twenty": "2", "thirty": "3", "forty": "4", "fifty": "5", "sixty": "6",
         "seventy": "7", "eighty": "8", "ninety": "9"}
_OH = {"oh", "o"}
_NEGATORS = {"not", "never", "dont", "without"}
_NUMBER_FRAMING = {"press", "option", "number", "please", "pressing", "i", "choose", "pick"}
_SPOKEN_KEYS = {"1": "1", "one": "1", "2": "2", "two": "2", "3": "3", "three": "3",
                "0": "0", "zero": "0"}
_MENU_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments"},
    "cancel": {"cancel", "cancellation", "canceling", "cancelling", "cancelled"},
    "hours": {"hours", "hour"},
    "agent": {"agent", "representative", "operator", "person", "human"},
}
_MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
_QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
_YES = {"yes", "yeah", "yep", "sure", "yup"}
_NO = {"no", "nope", "nothing", "bye", "goodbye"}
_INTERRUPTIBLE = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}
_EPS_DIGITS = 9


def _norm(text):
    return text.lower().replace("\u2019", "'").replace("\u2018", "'").replace("\u02bc", "'")


def _tokens(text):
    return re.findall(r"[a-z]+(?:'[a-z]+)*|\d+", _norm(text))


def _num(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # an int too large for a float
        return False


def _digit_runs(words):
    """Split an utterance into runs of spoken digits.

    Returns [(digits, leading_oh_count)]. Fillers inside a run are skipped;
    any other word ends the run. "oh"/"o" count as 0 only inside a run that
    also holds a real digit, so "oh, it's 1 2 3 4" gives "1234".
    """
    runs = []
    cur, lead, real = "", 0, False

    def close():
        if cur and real:
            runs.append((cur, lead))

    i = 0
    while i < len(words):
        w = words[i]
        piece, is_oh = None, False
        if w.isdigit():
            piece = w
        elif w == "zero":
            piece = "0"
        elif w in _OH:
            piece, is_oh = "0", True
        elif w in _UNITS:
            piece = _UNITS[w]
        elif w in _TEENS:
            piece = _TEENS[w]
        elif w in _TENS:
            nxt = words[i + 1] if i + 1 < len(words) else None
            if nxt in _UNITS:
                piece = _TENS[w] + _UNITS[nxt]
                i += 1
            else:
                piece = _TENS[w] + "0"
        elif w in _FILLERS and cur:
            i += 1
            continue
        if piece is None:
            close()
            cur, lead, real = "", 0, False
        else:
            if is_oh and not real:
                lead += 1
            if not is_oh:
                real = True
            cur += piece
        i += 1
    close()
    return runs


def _spoken_pin(words, n):
    """(digits, complete) for a spoken PIN attempt, or (None, False) if no digits.

    A run of exactly n digits is the attempt (the last one if several). A longer
    run is a wrong attempt. Shorter runs are a partial PIN that the next
    utterance or keys can complete.
    """
    runs = _digit_runs(words)
    if not runs:
        return None, False
    exact = []
    for d, lead in runs:
        if len(d) == n:
            exact.append(d)
        elif len(d) > n and len(d) - lead <= n:
            exact.append(d[len(d) - n:])  # drop a leading "oh"
    if exact:
        return exact[-1], True
    for d, _ in runs:
        if len(d) > n:
            return d, True
    return "".join(d for d, _ in runs), False


def _is_negator(w):
    return w in _NEGATORS or w.endswith("n't")


def _menu_choice(words):
    """The menu option an utterance asks for, or None.

    Negated options ("not cancel") are skipped. A specific option outranks
    "agent" ("a person for billing" is billing); otherwise the first option
    mentioned wins. A bare option number ("one", "press 0") picks that key.
    """
    found = []
    negate = False  # a negator cancels the next option mentioned
    for w in words:
        if _is_negator(w):
            negate = True
            continue
        for name, vocab in _MENU_WORDS.items():
            if w in vocab:
                if not negate and name not in found:
                    found.append(name)
                negate = False
                break
    specific = [c for c in found if c != "agent"]
    if specific:
        return specific[0]
    if found:
        return found[0]
    rest = [w for w in words if w not in _NUMBER_FRAMING and w not in _FILLERS]
    if len(rest) == 1 and rest[0] in _SPOKEN_KEYS:
        return _MENU_KEYS[_SPOKEN_KEYS[rest[0]]]
    return None


def _param(value, default, cast, minimum=None):
    try:
        v = cast(value)
        if cast is float and not math.isfinite(v):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        v = cast(default)
    if minimum is not None and v < minimum:
        v = minimum
    return v


def _parse(raw):
    """Return (event, None) or (None, error_code)."""
    try:
        ev = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None, "bad_json"
    if not isinstance(ev, dict):
        return None, "bad_json"
    t = ev.get("t")
    if not _num(t) or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in _TYPES:
        return None, "bad_type"
    if typ == "amd":
        if ev.get("result") not in _AMD_RESULTS:
            return None, "bad_field"
    elif typ == "user":
        if not isinstance(ev.get("text"), str):
            return None, "bad_field"
        if "conf" in ev:
            c = ev["conf"]
            if not _num(c) or c < 0 or c > 1:
                return None, "bad_field"
    elif typ == "dtmf":
        d = ev.get("digit")
        if not isinstance(d, str) or d not in _DTMF_KEYS:
            return None, "bad_field"
    elif typ == "transfer":
        if ev.get("status") not in _TRANSFER_STATUSES:
            return None, "bad_field"
    return ev, None


class _Call:
    def __init__(self, amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail):
        self.amd_timeout = _param(amd_timeout, 3.0, float, 0.0)
        self.beep_timeout = _param(beep_timeout, 5.0, float, 0.0)
        self.no_input = _param(no_input, 5.0, float, 0.0)
        self.max_retries = _param(max_retries, 2, int, 0)
        self.min_conf = _param(min_conf, 0.6, float)
        self.prompt_len = _param(prompt_len, 2.0, float, 0.0)
        self.vm_len = _param(vm_len, 12.0, float, 0.0)
        self.transfer_timeout = _param(transfer_timeout, 20.0, float, 0.0)
        # A PIN with no digits can never be matched, so every attempt fails.
        self.pin = "".join(ch for ch in str(pin) if ch.isdigit()) or str(pin)
        self.leave_voicemail = bool(leave_voicemail)

        self.phase = "pre"   # pre detect beep_wait vm verify menu anything_else notice closing transfer done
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

        self.timer = None          # (deadline, kind, completion)
        self.prompt = None         # prompt currently playing
        self.after_prompt = None   # what happens when it finishes
        self.closing_outcome = None
        self.step_retries = 0
        self.pin_failures = 0
        self.keyed = ""            # PIN digits collected so far (keyed or spoken)
        self.heard = False         # caller gave real input since the greeting
        self.transfer_target = None
        self.tried_front_desk = False
        self.pending_queue = None

    # ---- helpers -------------------------------------------------------
    def _step(self, name):
        if not self.steps or self.steps[-1] != name:
            self.steps.append(name)

    def _finish(self, outcome, t, by):
        self.outcome = outcome
        self.ended_at = t
        self.hung_up_by = by
        self.phase = "done"
        self.timer = None
        self.prompt = None

    def _say(self, prompt, t, after, dur=None):
        dur = self.prompt_len if dur is None else dur
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.after_prompt = after
        self.timer = (round(t + dur, _EPS_DIGITS), "prompt_done", True)

    def _hangup(self, t, outcome):
        self.actions.append({"t": t, "do": "hangup"})
        self._finish(outcome, t, "agent")

    def _listen(self, t):
        self.prompt = None
        self.timer = (round(t + self.no_input, _EPS_DIGITS), "no_input", False)

    # ---- timers --------------------------------------------------------
    def advance(self, t):
        """Fire every timer due before an event at time t (None = flush none)."""
        while self.timer is not None and self.phase != "done":
            deadline, kind, completion = self.timer
            if not (deadline < t or (completion and deadline <= t)):
                break
            self.timer = None
            self._fire(kind, deadline)

    def _fire(self, kind, at):
        if kind == "amd_timeout":
            self.amd = "unknown"
            self._greet(at)
        elif kind == "beep_timeout":
            self._voicemail(at)
        elif kind == "prompt_done":
            after = self.after_prompt
            self.prompt = None
            if after == "listen":
                self._listen(at)
            elif after == "transfer":
                self._transfer(self.pending_queue, at)
            elif after == "hangup":
                self._hangup(at, self.closing_outcome)
        elif kind == "no_input":
            self.keyed = ""
            if self.phase == "anything_else":
                self.phase = "menu"
            self._no_match(at)
        elif kind == "transfer_timeout":
            self._transfer_failed(at)

    # ---- flow pieces ---------------------------------------------------
    def _greet(self, t):
        self.phase = "verify"
        self._step("verify")
        self.step_retries = 0
        self._say("greet_verify", t, "listen")

    def _machine(self, t, beep_heard):
        """Go to the voicemail flow (from detection, or late in an unknown call)."""
        self.amd = "machine"
        self.prompt = None
        self.timer = None
        self.phase = "beep_wait"
        self._step("vm")
        if not self.leave_voicemail:
            self._hangup(t, "voicemail_skipped")
        elif beep_heard:
            self._voicemail(t)
        else:
            self.timer = (round(t + self.beep_timeout, _EPS_DIGITS), "beep_timeout", False)

    def _voicemail(self, t):
        self.phase = "vm"
        self.closing_outcome = "voicemail_left"
        self._say("voicemail", t, "hangup", dur=self.vm_len)

    def _menu(self, t, prompt="menu"):
        self.phase = "menu"
        self._step("menu")
        if prompt == "menu":
            self.step_retries = 0
        self._say(prompt, t, "listen")

    def _goodbye(self, t, outcome):
        self.phase = "closing"
        self.closing_outcome = outcome
        self._say("goodbye", t, "hangup")

    def _notice(self, queue, t):
        self.phase = "notice"
        self._step("transfer")
        self.pending_queue = queue
        self._say("transfer_notice", t, "transfer")

    def _transfer(self, queue, t):
        self.phase = "transfer"
        self._step("transfer")
        self.transfer_target = queue
        if queue == "front_desk":
            self.tried_front_desk = True
        self.actions.append({"t": t, "do": "transfer", "to": queue})
        self.timer = (round(t + self.transfer_timeout, _EPS_DIGITS), "transfer_timeout", False)

    def _transfer_failed(self, t):
        if not self.tried_front_desk:
            self._transfer("front_desk", t)
            return
        self.phase = "closing"
        self.closing_outcome = "transfer_failed"
        self._say("transfer_failed", t, "hangup")

    def _no_match(self, t):
        if self.step_retries < self.max_retries:
            self.step_retries += 1
            self.retries += 1
            if self.phase == "verify":
                self._say("retry_verify", t, "listen")
            else:
                self._menu(t, "retry_menu")
        else:
            self._notice("front_desk", t)

    def _wrong_pin(self, t):
        self.pin_failures += 1
        self.keyed = ""
        if self.pin_failures >= 3:
            self._goodbye(t, "verify_failed")
        else:
            # Wrong PINs follow the three-strikes rule, not the max_retries
            # hand-off, but each re-prompt still counts in `retries`.
            self.retries += 1
            self._say("retry_verify", t, "listen")

    def _check_pin(self, digits, t):
        self.keyed = ""
        if digits == self.pin:
            self.verified = True
            self._menu(t)
        else:
            self._wrong_pin(t)

    def _choose(self, choice, t):
        if choice == "hours":
            self.phase = "anything_else"
            self._step("anything_else")
            self.step_retries = 0
            self._say("hours", t, "listen")
        else:
            self._notice(_QUEUES[choice], t)

    # ---- events --------------------------------------------------------
    def event(self, ev):
        t = ev["t"]
        typ = ev["type"]
        if typ == "connect":
            self.phase = "detect"
            self._step("detect")
            self.timer = (round(t + self.amd_timeout, _EPS_DIGITS), "amd_timeout", False)
            return
        if self.phase == "done":
            return
        if typ == "hangup":
            if self.phase == "closing":
                self._finish(self.closing_outcome, t, "caller")
            else:
                self._finish("abandoned", t, "caller")
            return
        if typ == "transfer":
            if ev["status"] == "answered":
                self.transferred_to = self.transfer_target
                self._finish("transferred", t, None)
            else:
                self.timer = None
                self._transfer_failed(t)
            return

        if self.phase == "detect":
            if typ == "amd":
                self.amd = ev["result"]
                self.timer = None
                if ev["result"] == "machine":
                    self._machine(t, beep_heard=False)
                else:
                    self._greet(t)
            elif typ == "beep":
                # a beep before any verdict means an answering machine
                self._machine(t, beep_heard=True)
            elif typ == "user" and not self._low_conf(ev) and _tokens(ev["text"]):
                self.amd = "human"
                self.timer = None
                self._greet(t)
            elif typ == "dtmf":
                self.amd = "human"
                self.timer = None
                self._greet(t)
            return
        if self.phase == "beep_wait":
            if typ == "beep":
                self.timer = None
                self._voicemail(t)
            return
        # The detector gave up ("unknown") and we greeted, but nobody has
        # answered yet: a beep or a late "machine" verdict still means a machine.
        if self.phase == "verify" and self.amd == "unknown" and not self.heard:
            if typ == "beep" or (typ == "amd" and ev["result"] == "machine"):
                self._machine(t, beep_heard=(typ == "beep"))
                return
            if typ == "amd":
                self.amd = ev["result"]
                return
        if self.phase in ("verify", "menu", "anything_else") and typ in ("user", "dtmf"):
            self._input(ev, t)

    def _low_conf(self, ev):
        conf = ev.get("conf", 1.0)
        return conf < self.min_conf

    def _interrupt(self, t):
        if self.prompt is not None and self.prompt in _INTERRUPTIBLE:
            self.interrupts.append({"t": t, "prompt": self.prompt})
            self.prompt = None
            self.timer = None
            return True
        return False

    def _input(self, ev, t):
        if ev["type"] == "user":
            words = _tokens(ev["text"])
            if not words or all(w in _FILLERS for w in words):
                return  # fillers: neither an interruption nor an answer
            if self._low_conf(ev):
                if self.prompt is None:
                    # unrecognised speech while listening is a no-match
                    self.keyed = ""
                    if self.phase == "anything_else":
                        self.phase = "menu"
                    self._no_match(t)
                return  # never interrupts a prompt
            self._interrupt(t)
            if self.prompt is not None:
                return  # a prompt that cannot be talked over
            self.heard = True
            self._speech(words, _norm(ev["text"]), t)
        else:
            if self.prompt is not None and not self._interrupt(t):
                return
            self.heard = True
            self._key(ev["digit"], t)

    def _speech(self, words, text, t):
        if self.phase == "verify":
            digits, complete = _spoken_pin(words, len(self.pin))
            if digits is None:
                self.keyed = ""
                self._no_match(t)
            elif complete:
                self._check_pin(digits, t)
            else:
                # part of the PIN: wait for the rest, spoken or keyed
                self.keyed += digits
                if len(self.keyed) >= len(self.pin):
                    self._check_pin(self.keyed, t)
                else:
                    self._listen(t)
            return
        choice = _menu_choice(words)
        if choice:
            self._choose(choice, t)
            return
        if self.phase == "anything_else":
            if (any(w in _NO for w in words) or "that's all" in text
                    or "thats all" in text or "that is all" in text):
                self._goodbye(t, "completed")
            elif any(w in _YES for w in words):
                self._menu(t)
            else:
                self.step_retries = 0
                self.phase = "menu"
                self._no_match(t)
            return
        self._no_match(t)

    def _key(self, digit, t):
        if self.phase == "verify":
            if digit not in "0123456789":
                self._listen(t)
                return
            self.keyed += digit
            if len(self.keyed) >= len(self.pin):
                self._check_pin(self.keyed, t)
            else:
                self._listen(t)
            return
        choice = _MENU_KEYS.get(digit)
        if choice:
            self._choose(choice, t)
        elif self.phase == "anything_else":
            self.step_retries = 0
            self.phase = "menu"
            self._no_match(t)
        else:
            self._no_match(t)


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    errors = []
    if isinstance(lines, (str, bytes)):
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except TypeError:
        lines = []

    connected = False
    ended = False
    end_t = None
    last_t = None

    for n, raw in enumerate(lines, start=1):
        if isinstance(raw, bytes):
            try:
                raw = raw.decode("utf-8")
            except UnicodeDecodeError:
                errors.append((n, "bad_json"))
                continue
        if not isinstance(raw, str):
            errors.append((n, "bad_json"))
            continue
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        ev, code = _parse(s)
        if code:
            errors.append((n, code))
            continue
        ev["t"] = float(ev["t"])
        t, typ = ev["t"], ev["type"]
        if ended:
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
        call.advance(t)
        if typ == "transfer" and call.phase != "transfer":
            # no transfer is waiting for a status
            errors.append((n, "stray_transfer"))
            continue
        if typ == "end":
            ended = True
            end_t = t
            continue
        if typ == "connect":
            connected = True
        call.event(ev)

    if call.phase != "done":
        stop = end_t if end_t is not None else last_t
        if stop is not None:
            call.advance(stop)
        if call.phase != "done":
            call.outcome = "incomplete" if connected else "no_answer"
            call.ended_at = stop
            call.hung_up_by = None

    return {
        "outcome": call.outcome,
        "ended_at": call.ended_at,
        "hung_up_by": call.hung_up_by,
        "amd": call.amd,
        "verified": call.verified,
        "transferred_to": call.transferred_to,
        "steps": call.steps,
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
        outcome += " -> " + str(r["transferred_to"])
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        "outcome: " + outcome,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            r.get("amd") or "-", "yes" if r.get("verified") else "no",
            int(r.get("retries") or 0), len(r.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"),
    ]
    rows = []
    for a in r.get("actions") or []:
        if not isinstance(a, dict):
            continue
        do = str(a.get("do", ""))
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        t = a.get("t")
        rows.append(("%.3f" % float(t) if _num(t) else _fmt_t(t), do, detail))
    # the time column is 6 wide, wider only when a time needs it (100 s or more)
    w = max([6] + [len(ts) for ts, _, _ in rows])
    out.append("%*s  %-8s  %s" % (w, "t", "action", "detail"))
    for ts, do, detail in rows:
        out.append(("%*s  %-8s  %s" % (w, ts, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for line_no, code in errors:
            out.append("  line %s: %s" % (line_no, code))
    return "\n".join(out)
