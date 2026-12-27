"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a short text report.

Decisions the brief leaves open (kept in one place so they are easy to review):

* Times: an input that arrives exactly at a deadline still counts ("up to");
  a timer fires before any later event, and at ``end`` every timer due at or
  before the end time fires first.
* AMD: ``unknown`` (or no result within ``amd_timeout``) is handled like a
  human. Any confident caller speech or a key press before the AMD result
  means human. A beep logged before a ``machine`` result counts as the beep.
  AMD/beep events once the decision is made are ignored.
* Machine: with ``leave_voicemail`` off the agent hangs up at once
  (``voicemail_skipped``). Otherwise it waits for the beep; with no beep by
  ``beep_timeout`` it starts the voicemail anyway.
* PIN: entries are as long as ``pin`` (4 by default). Speech is read as runs
  of consecutive digits / number words ("oh" is 0 only beside other digits);
  a run of PIN length is the entry, so "Oh, it's 1234" is 1234. Shorter
  spoken parts ("one two") and keyed digits add up until the PIN length is
  reached (``#`` submits early, ``*`` clears). Speech with no digits while a
  partial entry is pending is ignored. An entry of the wrong length, or a
  partial entry left by silence, is a wrong PIN. Wrong PINs re-prompt with ``retry_verify`` but are not counted in
  ``retries`` (which counts silence / no-match re-prompts only).
* Retries are budgeted per step (``max_retries`` each); ``retries`` in the
  result is the total.
* Barge-in: ``greet_verify``, ``retry_verify``, ``menu``, ``retry_menu`` and
  ``hours`` can be interrupted; ``goodbye``, ``transfer_notice``,
  ``transfer_failed`` and ``voicemail`` cannot (input during them is ignored).
  Fillers (speech made only of filler words: "uh", "uh ok", "um, um") and
  low-confidence speech are ignored everywhere after detection: they never
  interrupt, are not a no-match, and the ``no_input`` timer keeps running.
* Menu speech: a keyword intent wins ("press 1" / "option two" also work
  when the utterance is just the number and filler words like "press").
  A keyword shortly after a negation ("I don't want to cancel") is dropped;
  "agent" words give way to a more specific intent; two different intents
  are a no-match.
* After ``hours`` the agent asks "anything else": no -> goodbye
  (``completed``), yes -> menu, a menu choice is acted on, "thanks" alone
  -> goodbye, silence or other input re-prompts with ``retry_menu``.
* Transfers: a failed transfer (busy / no_answer / failed, or no status
  within ``transfer_timeout``) falls back to ``front_desk`` once, also when
  the failed queue was ``front_desk`` ("try front_desk once before giving
  up"). When nothing is left the agent says ``transfer_failed`` and hangs up.
  A transfer status belongs to the transfer in progress when it arrives.
* Once the outcome is decided (goodbye, transfer_failed, voicemail playing),
  a caller hangup keeps that outcome but sets ``hung_up_by`` to ``caller``.
  A transfer that is answered ends the agent's part of the call
  (``hung_up_by`` is None). Nothing is recorded after the log's ``end``: if a
  closing prompt is still playing then, the decided outcome stands with
  ``ended_at`` = end time, no agent hangup and ``hung_up_by`` None; a
  voicemail that had not started playing by then is ``incomplete``.
* No ``connect`` in the log -> ``no_answer``. Log ends while the call is still
  in progress -> ``incomplete``.
"""

import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

INTERRUPTIBLE = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")

# Speech that consists only of these words is a filler ("uh", "uh ok", "um, um").
FILLER_WORDS = {
    "uh", "um", "uhm", "umm", "uhh", "er", "erm", "ah", "eh", "hmm", "hm", "mm",
    "mhm", "ok", "okay", "oh", "huh", "k",
}

NUMBER_WORDS = {
    "zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
WEAK_ZEROS = ("oh", "o")    # only digits when next to other digits

MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
MENU_WORDS = {
    "billing": "billing", "bill": "billing", "bills": "billing",
    "payment": "billing", "payments": "billing", "invoice": "billing",
    "cancel": "cancel", "cancellation": "cancel", "cancelling": "cancel",
    "canceling": "cancel", "cancelled": "cancel", "canceled": "cancel",
    "hours": "hours", "open": "hours", "opening": "hours",
    "agent": "agent", "representative": "agent", "operator": "agent",
    "human": "agent", "person": "agent", "someone": "agent",
}
# Words that may surround a spoken menu number ("press 1", "option two please").
MENU_NUMBER_WORDS = {
    "press", "pressing", "option", "number", "choose", "select", "pick", "please",
    "i", "ill", "id", "want", "the", "um", "uh", "ok", "okay", "key",
}
NEGATIONS = {"not", "dont", "never", "doesnt", "didnt", "wont", "cant"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye"}
NO_PHRASES = ("that's all", "that is all", "thats all", "all set", "i'm good",
              "im good", "no thanks", "no thank you")
THANKS_PHRASES = ("thanks", "thank you", "thankyou")

FRONT_DESK = "front_desk"


def _r(x):
    return round(x, 6)


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _norm(text):
    text = text.lower()
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    return " ".join(text.split())


def _tokens(text):
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).split()


def _words(text):
    """Lower-case words with apostrophes dropped ("don't" -> "dont")."""
    return _norm(text).replace("'", "").split()


def _digit_runs(text):
    """Digit strings for each run of consecutive digit tokens in speech.

    "Oh, it's 1234" -> ["1234"]; "I have 2 accounts, pin 1234" -> ["2", "1234"];
    "one two three four" -> ["1234"]. "oh" / "o" count as 0 only inside a run
    that also has a real digit.
    """
    runs, cur = [], []

    def close():
        if cur and any(tok not in WEAK_ZEROS for tok in cur):
            runs.append("".join(tok if tok.isdigit() else NUMBER_WORDS[tok] for tok in cur))
        cur.clear()

    for tok in _tokens(text):
        if tok.isdigit() or tok in NUMBER_WORDS:
            cur.append(tok)
        else:
            close()
    close()
    return runs


def _menu_choice_from_text(text):
    """Menu choice in speech, or None when there is none or it is ambiguous."""
    words = _words(text)
    intents = []
    for i, w in enumerate(words):
        intent = MENU_WORDS.get(w)
        if intent is None:
            continue
        if any(x in NEGATIONS for x in words[max(0, i - 3):i]):
            continue    # "I don't want to cancel"
        if intent not in intents:
            intents.append(intent)
    if len(intents) > 1 and "agent" in intents:
        intents.remove("agent")     # "can someone tell me your hours" -> hours
    if len(intents) == 1:
        return intents[0]
    if intents:
        return None                 # two different requests: ask again
    digits = [w for w in words if w.isdigit() or (w in NUMBER_WORDS and w not in WEAK_ZEROS)]
    others = [w for w in words if w not in digits and w not in MENU_NUMBER_WORDS]
    if len(digits) == 1 and not others:
        d = digits[0] if digits[0].isdigit() else NUMBER_WORDS[digits[0]]
        return MENU_KEYS.get(d)
    return None


def _finite(v):
    try:
        return math.isfinite(v)
    except (OverflowError, TypeError, ValueError):
        return False


def _validate(ev):
    """Return an error code for a parsed event, or None when it is well formed."""
    if not isinstance(ev, dict):
        return "bad_json"
    t = ev.get("t")
    if not _is_number(t) or not _finite(t) or t < 0:
        return "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return "bad_type"
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS:
            return "bad_field"
    elif typ == "user":
        if not isinstance(ev.get("text"), str):
            return "bad_field"
        conf = ev.get("conf")
        if conf is not None:
            if not _is_number(conf) or not _finite(conf) or conf < 0 or conf > 1:
                return "bad_field"
    elif typ == "dtmf":
        d = ev.get("digit")
        if isinstance(d, bool):
            return "bad_field"
        if isinstance(d, int) and 0 <= d <= 9:
            ev["digit"] = str(d)
        elif not (isinstance(d, str) and len(d) == 1 and d in DTMF_DIGITS):
            return "bad_field"
    elif typ == "transfer":
        if ev.get("status") not in TRANSFER_STATUSES:
            return "bad_field"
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
        # keyed entries are submitted once this many digits are in (or on #)
        self.pin_len = len(self.pin) if self.pin.isdigit() else 4
        self.leave_voicemail = bool(leave_voicemail)

        self.connected = False
        self.ended = False          # `end` event seen
        self.done = False           # call over for the agent
        self.outcome = None
        self.final_outcome = None   # decided while a closing prompt plays
        self.ended_at = None
        self.hung_up_by = None
        self.amd = None
        self.verified = False
        self.transferred_to = None
        self.steps = []
        self.actions = []
        self.interrupts = []
        self.retries = 0
        self.errors = []

        self.state = "idle"         # idle detect vm_wait verify menu anything_else
        #                             notice transfer closing
        self.timer = None           # (deadline, kind)
        self.prompt = None          # (id, start, end) of the prompt now playing
        self.step_retries = 0
        self.wrong_pins = 0
        self.digits = ""
        self.queue = None
        self.fallback_used = False
        self.early_beep = False     # beep heard before the AMD result
        self.last_t = None

    # ----- recording helpers -------------------------------------------------

    def _step(self, name):
        if not self.steps or self.steps[-1] != name:
            self.steps.append(name)

    def _say(self, t, prompt, length=None):
        length = self.prompt_len if length is None else length
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = (prompt, t, _r(t + length))
        return self.prompt[2]

    def _playing(self, t):
        return self.prompt is not None and t < self.prompt[2]

    def _finish(self, t, outcome, by):
        self.done = True
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.timer = None
        self.prompt = None
        self.state = "over"

    def _agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self._finish(t, outcome, "agent")

    # ----- flow pieces -------------------------------------------------------

    def _listen(self, step, prompt, t):
        """Say an input prompt and wait for the caller."""
        self.state = step
        self.digits = ""
        end = self._say(t, prompt)
        self.timer = (_r(end + self.no_input), "no_input")

    def _enter(self, step, prompt, t):
        if self.state != step:
            self.step_retries = 0
        self._step(step)
        self._listen(step, prompt, t)

    def _closing(self, t, prompt, outcome, length=None):
        self.state = "closing"
        self.final_outcome = outcome
        end = self._say(t, prompt, length)
        self.timer = (end, "closing")

    def _handoff(self, t, queue):
        self._step("transfer")
        self.state = "notice"
        self.queue = queue
        end = self._say(t, "transfer_notice")
        self.timer = (end, "do_transfer")

    def _do_transfer(self, t, queue):
        self.state = "transfer"
        self.queue = queue
        self.prompt = None
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.timer = (_r(t + self.transfer_timeout), "transfer_timeout")

    def _transfer_result(self, t, status):
        if status == "answered":
            self.transferred_to = self.queue
            self._finish(t, "transferred", None)
            return
        if not self.fallback_used:
            self.fallback_used = True
            self._do_transfer(t, FRONT_DESK)
            return
        self._closing(t, "transfer_failed", "transfer_failed")

    def _start_human(self, t):
        self._enter("verify", "greet_verify", t)

    def _start_machine(self, t):
        self._step("vm")
        if not self.leave_voicemail:
            self._agent_hangup(t, "voicemail_skipped")
            return
        if self.early_beep:
            self._leave_voicemail(t)
            return
        self.state = "vm_wait"
        self.timer = (_r(t + self.beep_timeout), "beep_timeout")

    def _leave_voicemail(self, t):
        self._closing(t, "voicemail", "voicemail_left", self.vm_len)

    def _no_match(self, t):
        """Silence or no match in an input step."""
        if self.state == "verify" and self.digits:
            # a partial keyed PIN left hanging counts as a wrong PIN
            self._wrong_pin(t)
            return
        if self.step_retries < self.max_retries:
            self.step_retries += 1
            self.retries += 1
            if self.state == "verify":
                self._listen("verify", "retry_verify", t)
            else:
                if self.state != "menu":
                    self._step("menu")
                    self.state = "menu"
                self._listen("menu", "retry_menu", t)
        else:
            self._handoff(t, FRONT_DESK)

    def _wrong_pin(self, t):
        self.wrong_pins += 1
        self.digits = ""
        if self.wrong_pins >= 3:
            self._closing(t, "goodbye", "verify_failed")
        else:
            self._listen("verify", "retry_verify", t)

    def _check_pin(self, t, entry):
        if entry == self.pin:
            self.verified = True
            self._enter("menu", "menu", t)
        else:
            self._wrong_pin(t)

    def _menu_choice(self, t, choice):
        if choice == "hours":
            self.step_retries = 0
            self._step("anything_else")
            self._listen("anything_else", "hours", t)
        else:
            self._handoff(t, QUEUES[choice])

    # ----- timers ------------------------------------------------------------

    def _fire(self):
        deadline, kind = self.timer
        self.timer = None
        if kind == "amd":
            self.amd = "unknown"
            self._start_human(deadline)
        elif kind == "beep_timeout":
            self._leave_voicemail(deadline)
        elif kind == "no_input":
            self._no_match(deadline)
        elif kind == "do_transfer":
            self._do_transfer(deadline, self.queue)
        elif kind == "transfer_timeout":
            self._transfer_result(deadline, "no_answer")
        elif kind == "closing":
            self._agent_hangup(deadline, self.final_outcome)

    def _advance(self, t, inclusive):
        guard = 0
        while self.timer is not None and not self.done:
            due = self.timer[0]
            if due < t or (inclusive and due <= t):
                self._fire()
            else:
                break
            guard += 1
            if guard > 10000:
                break

    # ----- input handling ----------------------------------------------------

    def _speech_kind(self, ev):
        """Return 'ignore', 'low' or 'ok' for a user event."""
        text = ev.get("text", "")
        norm = _norm(text)
        if not norm:
            return "ignore"
        conf = ev.get("conf")
        if conf is not None and conf < self.min_conf:
            return "low"
        if all(w in FILLER_WORDS for w in _words(text)):
            return "filler"
        return "ok"

    def _input(self, t, ev):
        typ = ev["type"]
        if self.state not in ("verify", "menu", "anything_else"):
            return
        if typ == "user":
            kind = self._speech_kind(ev)
            if kind != "ok":
                return      # empty, filler or low-confidence speech is not heard
        if self._playing(t):
            self.interrupts.append({"t": _r(t), "prompt": self.prompt[0]})
            self.prompt = None
        if self.state == "verify":
            self._verify_input(t, ev)
        elif self.state == "menu":
            self._menu_input(t, ev)
        else:
            self._anything_else_input(t, ev)

    def _verify_input(self, t, ev):
        if ev["type"] == "dtmf":
            d = ev["digit"]
            if d == "*":
                self.digits = ""
                self.timer = (_r(t + self.no_input), "no_input")
                return
            if d == "#":
                if self.digits:
                    entry, self.digits = self.digits, ""
                    self._check_pin(t, entry)
                else:
                    self._no_match(t)
                return
            self.digits += d
            if len(self.digits) >= self.pin_len:
                entry, self.digits = self.digits, ""
                self._check_pin(t, entry)
            else:
                self.timer = (_r(t + self.no_input), "no_input")
            return
        runs = _digit_runs(ev["text"])
        full = [r for r in runs if len(r) == self.pin_len]
        if full:
            self.digits = ""
            self._check_pin(t, full[-1])
            return
        if not runs:
            if self.digits:
                return      # "hang on" in the middle of a keyed PIN: keep waiting
            self._no_match(t)
            return
        self.digits += "".join(runs)
        if len(self.digits) >= self.pin_len:
            entry, self.digits = self.digits, ""
            self._check_pin(t, entry)
        else:
            # part of a PIN ("one two"): wait for the rest, spoken or keyed
            self.timer = (_r(t + self.no_input), "no_input")

    def _menu_input(self, t, ev):
        if ev["type"] == "dtmf":
            choice = MENU_KEYS.get(ev["digit"])
        else:
            choice = _menu_choice_from_text(ev["text"])
        if choice is None:
            self._no_match(t)
        else:
            self._menu_choice(t, choice)

    def _anything_else_input(self, t, ev):
        if ev["type"] == "dtmf":
            choice = MENU_KEYS.get(ev["digit"])
            if choice is None:
                self._no_match(t)
            else:
                self._menu_choice(t, choice)
            return
        text = ev["text"]
        choice = _menu_choice_from_text(text)
        if choice is not None:
            self._menu_choice(t, choice)
            return
        norm = _norm(text)
        toks = set(_words(text))
        if toks & NO_WORDS or any(p in norm for p in NO_PHRASES):
            self._closing(t, "goodbye", "completed")
            return
        if toks & YES_WORDS:
            self._enter("menu", "menu", t)
            return
        if any(p in norm for p in THANKS_PHRASES):
            self._closing(t, "goodbye", "completed")
            return
        self._no_match(t)

    # ----- main event entry --------------------------------------------------

    def handle(self, lineno, ev):
        typ = ev["type"]
        t = float(ev["t"])
        if self.ended:
            self.errors.append((lineno, "after_end"))
            return
        if self.last_t is not None and t < self.last_t:
            self.errors.append((lineno, "out_of_order"))
            return
        if not self.connected and typ not in ("connect", "end"):
            self.errors.append((lineno, "before_connect"))
            return
        if typ == "connect" and self.connected:
            self.errors.append((lineno, "dup_connect"))
            return
        self.last_t = t

        if typ == "transfer":
            self._advance(t, False)
            if self.done or self.state != "transfer":
                self.errors.append((lineno, "stray_transfer"))
                return

        if typ == "end":
            self.ended = True
            self._advance(t, True)
            if not self.done:
                if not self.connected:
                    self._finish(t, "no_answer", None)
                elif self.state == "closing" and self.prompt is not None:
                    self._cut_closing(t)
                else:
                    self._finish(t, "incomplete", None)
            return

        self._advance(t, False)
        if self.done:
            return

        if typ == "connect":
            self.connected = True
            self.state = "detect"
            self._step("detect")
            self.timer = (_r(t + self.amd_timeout), "amd")
            return

        if typ == "hangup":
            if self.state == "closing":
                outcome = self.final_outcome
            else:
                outcome = "abandoned"
            self._finish(t, outcome, "caller")
            return

        st = self.state
        if st == "detect":
            if typ == "amd":
                self.amd = ev["result"]
                self.timer = None
                if ev["result"] == "machine":
                    self._start_machine(t)
                else:
                    self._start_human(t)
            elif typ == "user":
                text = _norm(ev["text"])
                conf = ev.get("conf")
                if text and (conf is None or conf >= self.min_conf):
                    self.amd = "human"
                    self.timer = None
                    self._start_human(t)
            elif typ == "dtmf":
                self.amd = "human"
                self.timer = None
                self._start_human(t)
            elif typ == "beep":
                self.early_beep = True
            return
        if st == "vm_wait":
            if typ == "beep":
                self.timer = None
                self._leave_voicemail(t)
            return
        if st == "transfer":
            if typ == "transfer":
                self.timer = None
                self._transfer_result(t, ev["status"])
            return
        if typ in ("user", "dtmf"):
            self._input(t, ev)

    def _cut_closing(self, t):
        """The log ends while a closing prompt still plays.

        Nothing is recorded past the log's end: no agent hangup, ended_at is
        the end time. The decided outcome stands, except that a voicemail
        that had not started playing yet was not left.
        """
        prompt, start, _ = self.prompt
        outcome = self.final_outcome
        if prompt == "voicemail" and start >= t:
            outcome = "incomplete"
        self._finish(t, outcome, None)

    def finish_log(self):
        if not self.done:
            if not self.connected:
                self._finish(self.last_t if self.last_t is not None else 0.0,
                             "no_answer", None)
                if self.last_t is None:
                    self.ended_at = None
            else:
                self._finish(self.last_t, "incomplete", None)

    def result(self):
        return {
            "outcome": self.outcome,
            "ended_at": self.ended_at,
            "hung_up_by": self.hung_up_by,
            "amd": self.amd,
            "verified": self.verified,
            "transferred_to": self.transferred_to,
            "steps": list(self.steps),
            "actions": [dict(a) for a in self.actions],
            "interrupts": [dict(i) for i in self.interrupts],
            "retries": self.retries,
            "errors": list(self.errors),
        }


def _as_lines(lines):
    if lines is None:
        return []
    if isinstance(lines, bytes):
        lines = lines.decode("utf-8", "replace")
    if isinstance(lines, str):
        return lines.splitlines()
    try:
        return list(lines)
    except TypeError:
        return []


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    """Replay one call's event log and return what the agent did."""
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    for idx, raw in enumerate(_as_lines(lines), start=1):
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", "replace")
            if not isinstance(raw, str):
                call.errors.append((idx, "bad_json"))
                continue
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            try:
                ev = json.loads(s)
            except (ValueError, RecursionError):
                call.errors.append((idx, "bad_json"))
                continue
            code = _validate(ev)
            if code:
                call.errors.append((idx, code))
                continue
            call.handle(idx, ev)
        except Exception:  # never crash on a messy log
            call.errors.append((idx, "bad_field"))
    if not call.ended:
        call.finish_log()
    return call.result()


def _fmt_t(t):
    if t is None:
        return "-"
    try:
        return "%.3f" % float(t)
    except (TypeError, ValueError):
        return str(t)


def summary(result: dict) -> str:
    """Render a run_call result as the fixed-layout text summary."""
    r = result or {}
    outcome = r.get("outcome") or "-"
    line = "outcome: %s" % outcome
    if outcome == "transferred" and r.get("transferred_to"):
        line += " -> %s" % r["transferred_to"]
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        line,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            r.get("amd") or "-",
            "yes" if r.get("verified") else "no",
            int(r.get("retries") or 0),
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
        try:
            ts = "%6.3f" % float(a.get("t"))
        except (TypeError, ValueError):
            ts = "%6s" % a.get("t")
        out.append(("%s  %-8s  %s" % (ts, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for e in errors:
            try:
                out.append("  line %s: %s" % (e[0], e[1]))
            except (TypeError, IndexError, KeyError):
                out.append("  %s" % (e,))
    return "\n".join(out)
