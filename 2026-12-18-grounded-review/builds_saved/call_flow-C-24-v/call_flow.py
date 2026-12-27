"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders it as text.  Standard library only; never raises
on bad input lines (they are recorded in ``errors`` and skipped).

Decisions where the brief is open (kept deliberately simple):

* Timing: an input event that arrives exactly at a wait deadline (AMD, beep,
  no-input, transfer) is in time.  Agent actions scheduled at a prompt's end
  (transfer after ``transfer_notice``, hangup after ``goodbye`` /
  ``transfer_failed`` / ``voicemail``) happen before an event at the same time.
  At ``end`` every timer due at or before its time fires.
* AMD ``unknown`` and AMD timeout are handled as a human (greet); a timeout
  records ``amd: "unknown"``.  Caller speech or a key before the AMD result
  means human, except fillers and low-confidence speech (not "speaking").
* No beep within ``beep_timeout``: the voicemail is left at the deadline.
* Validation: ``"conf": null`` is no conf; a DTMF digit may be an int 0-9;
  keys A-D are valid but match nothing.
* Fillers ("uh", "ok", ...) are ignored everywhere.  Low-confidence speech is
  ignored while a prompt plays and is a no-match after it.  Keys always barge in.
* PIN: spoken digits (digit words, "oh" next to a digit = 0) and keys share
  one buffer that collects until ``len(pin)`` digits; ``#`` submits early, ``*``
  clears.  An utterance holding a run of exactly ``len(pin)`` digits is checked
  on its own ("I have 2 kids, it's 1234").  A partial entry followed by silence
  is a wrong PIN.  Wrong PINs re-prompt with
  ``retry_verify`` and count toward the 3-strike limit, not toward ``retries``.
* ``retries`` counts silence / no-match re-prompts; the ``max_retries`` limit is
  per step.  After ``hours`` (step ``anything_else``): "no" -> goodbye
  (completed), "yes" -> menu, a menu choice -> that choice, silence or
  no-match -> ``retry_menu`` (back in the menu step).
* A failed transfer to a queue other than ``front_desk`` is retried once at
  ``front_desk`` right away; if ``front_desk`` fails (or was the first target)
  the agent says ``transfer_failed`` and hangs up.  No status within
  ``transfer_timeout`` counts as a failure.
* A caller hangup during ``goodbye`` / ``transfer_failed`` / ``voicemail`` keeps
  that outcome (a machine cutting a message off is still ``voicemail_left``);
  any other caller hangup before the call is over is ``abandoned``.
"""

import json
import math
import re

AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
DTMF_DIGITS = "0123456789*#ABCD"

FILLERS = {"uh", "um", "umm", "uhm", "er", "erm", "ah", "eh", "hmm", "hm", "mm",
           "mhm", "ok", "okay", "oh", "huh", "uh-huh"}
DIGIT_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
               "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
MENU_WORDS = (
    ("billing", ("bill", "payment", "invoice", "charge")),
    ("cancel", ("cancel",)),
    ("hours", ("hour", "open", "opening", "close", "closing")),
    ("agent", ("agent", "representative", "operator", "human", "person", "someone")),
)
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please"}
NEGATIONS = {"not", "don't", "dont", "never"}
KEY_WORDS = {"press", "pressed", "pressing", "option", "number", "key", "choice", "dial"}
NO_WORDS = {"no", "nope", "nothing", "bye", "goodbye", "done", "nah"}
NO_PHRASES = ("that's all", "thats all", "that is all", "no thanks", "all set",
              "that's it", "thats it", "nothing else", "don't need", "dont need",
              "do not need", "i'm good", "im good", "i am good", "not today")

INTERACTIVE = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}


def _tokens(text):
    return re.findall(r"[a-z0-9']+(?:-[a-z0-9']+)*", text.lower())


def _is_filler(text):
    toks = _tokens(text)
    return not toks or all(tok in FILLERS for tok in toks)


ZERO_WORDS = {"oh", "o"}


def _digit_of(tok):
    if tok.isdigit():
        return tok
    return DIGIT_WORDS.get(tok)


def _spoken_digits(text, n=4):
    """Digits spoken in ``text``.

    Consecutive digit tokens form a run; "oh" is a zero next to a digit (a
    leading "oh" is dropped when it would make an ``n``-digit run too long).
    If some run has exactly ``n`` digits, the last such run is the answer
    ("I have 2 kids, it's 1234" -> "1234"); otherwise all digits are joined.
    """
    toks = []
    for tok in _tokens(text):
        toks.extend(part for part in tok.split("-") if part)
    runs, cur, lead_oh = [], "", False
    for i, tok in enumerate(toks):
        d = _digit_of(tok)
        if d is None and tok in ZERO_WORDS:
            nxt = _digit_of(toks[i + 1]) if i + 1 < len(toks) else None
            if cur or nxt is not None:
                if not cur:
                    lead_oh = True
                d = "0"
        if d is not None:
            cur += d
            continue
        if cur:
            runs.append((cur, lead_oh))
        cur, lead_oh = "", False
    if cur:
        runs.append((cur, lead_oh))
    runs = [r[1:] if lead and len(r) == n + 1 else r for r, lead in runs]
    exact = [r for r in runs if len(r) == n]
    if exact:
        return exact[-1]
    return "".join(runs)


def _menu_intent(text):
    toks = _tokens(text)
    if len(toks) == 1 and (toks[0] in MENU_KEYS or DIGIT_WORDS.get(toks[0]) in MENU_KEYS):
        return MENU_KEYS[toks[0] if toks[0] in MENU_KEYS else DIGIT_WORDS[toks[0]]]
    found = set()
    closing_account = "account" in toks
    for intent, stems in MENU_WORDS:
        for tok in toks:
            if any(tok.startswith(stem) for stem in stems):
                if intent == "hours" and tok.startswith("clos") and closing_account:
                    found.add("cancel")       # "close my account"
                else:
                    found.add(intent)
    if len(found) == 1:
        return found.pop()
    if found:
        return None
    # "press 2", "option two": a digit right after a key word
    keyed = [_digit_of(toks[i + 1]) for i in range(len(toks) - 1)
             if toks[i] in KEY_WORDS and _digit_of(toks[i + 1]) is not None]
    if len(keyed) == 1 and keyed[0] in MENU_KEYS:
        return MENU_KEYS[keyed[0]]
    return None


def _yes_no(text):
    words = _tokens(text)
    low = " ".join(words)
    if any(p in low for p in NO_PHRASES) or set(words) & NO_WORDS:
        return "no"
    for i, tok in enumerate(words):
        if tok in YES_WORDS and not (i and words[i - 1] in NEGATIONS):
            return "yes"            # "not sure" is no answer
    return None


def _number(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(float(v))
    except (OverflowError, ValueError):
        return False


def _validate(raw):
    """Return (event, None) or (None, code) for one non-blank line."""
    if not isinstance(raw, str):
        return None, "bad_json"
    try:
        ev = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None, "bad_json"
    if not isinstance(ev, dict):
        return None, "bad_json"
    t = ev.get("t")
    if not _number(t) or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return None, "bad_type"
    if typ == "amd" and ev.get("result") not in AMD_RESULTS:
        return None, "bad_field"
    if typ == "user":
        if not isinstance(ev.get("text"), str):
            return None, "bad_field"
        if ev.get("conf") is None:
            ev.pop("conf", None)        # "conf": null is the same as no conf
        else:
            c = ev["conf"]
            if not _number(c) or c < 0 or c > 1:
                return None, "bad_field"
    if typ == "dtmf":
        d = ev.get("digit")
        if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 9:
            d = ev["digit"] = str(d)
        if isinstance(d, str) and d in "abcd":
            d = ev["digit"] = d.upper()
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return None, "bad_field"
    if typ == "transfer" and ev.get("status") not in TRANSFER_STATUSES:
        return None, "bad_field"
    return ev, None


class _Call:
    def __init__(self, amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail):
        self.amd_timeout = float(amd_timeout)
        self.beep_timeout = float(beep_timeout)
        self.no_input = float(no_input)
        self.max_retries = max_retries
        self.min_conf = min_conf
        self.prompt_len = float(prompt_len)
        self.vm_len = float(vm_len)
        self.transfer_timeout = float(transfer_timeout)
        self.pin = str(pin)
        self.leave_voicemail = leave_voicemail

        self.connected = False
        self.ended = False          # an `end` event was seen
        self.finished = False       # the call is over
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
        self.errors = []

        self.step = None
        self.timer = None           # (deadline, kind, inclusive, data)
        self.prompt = None
        self.prompt_end = None
        self.step_retries = 0
        self.wrong_pins = 0
        self.keys = ""
        self.transfer_target = None   # queue we are waiting on
        self.tried_front_desk = False
        self.closing = None           # outcome decided, closing prompt playing

    # -- helpers ---------------------------------------------------------
    def enter(self, step):
        if self.step != step:
            self.steps.append(step)
            self.step = step
            self.step_retries = 0

    def say(self, t, prompt):
        self.actions.append({"t": float(t), "do": "say", "prompt": prompt})
        self.prompt = prompt
        length = self.vm_len if prompt == "voicemail" else self.prompt_len
        self.prompt_end = t + length
        return self.prompt_end

    def finish(self, t, outcome, by):
        self.finished = True
        self.outcome = outcome
        self.ended_at = None if t is None else float(t)
        self.hung_up_by = by
        self.timer = None
        self.transfer_target = None

    def listen(self, t, prompt):
        end = self.say(t, prompt)
        self.keys = ""
        self.timer = (end + self.no_input, "no_input", False, None)

    # -- timers ----------------------------------------------------------
    def fire_due(self, t, at_end=False):
        while self.timer is not None and not self.finished:
            deadline, kind, inclusive, data = self.timer
            if not (deadline < t or ((inclusive or at_end) and deadline <= t)):
                break
            self.timer = None
            self.on_timer(deadline, kind, data)

    def on_timer(self, t, kind, data):
        if kind == "amd_timeout":
            self.amd = "unknown"
            self.greet(t)
        elif kind == "beep_timeout":
            self.voicemail(t)
        elif kind == "no_input":
            if self.step == "verify" and self.keys:
                self.wrong_pin(t)
            else:
                self.no_match(t)
        elif kind == "do_transfer":
            self.do_transfer(t, data)
        elif kind == "transfer_timeout":
            self.transfer_failed(t)
        elif kind == "agent_hangup":
            self.actions.append({"t": float(t), "do": "hangup"})
            self.finish(t, data, "agent")

    # -- flow ------------------------------------------------------------
    def greet(self, t):
        self.enter("verify")
        self.wrong_pins = 0
        self.listen(t, "greet_verify")

    def voicemail(self, t):
        end = self.say(t, "voicemail")
        self.closing = "voicemail_left"   # a machine cutting the message off
        self.timer = (end, "agent_hangup", True, "voicemail_left")

    def goodbye(self, t, outcome):
        end = self.say(t, "goodbye")
        self.closing = outcome
        self.timer = (end, "agent_hangup", True, outcome)

    def handoff(self, t, queue):
        self.enter("transfer")
        end = self.say(t, "transfer_notice")
        self.timer = (end, "do_transfer", True, queue)

    def do_transfer(self, t, queue):
        self.enter("transfer")
        self.actions.append({"t": float(t), "do": "transfer", "to": queue})
        if queue == "front_desk":
            self.tried_front_desk = True
        self.transfer_target = queue
        self.timer = (t + self.transfer_timeout, "transfer_timeout", False, None)

    def transfer_failed(self, t):
        self.transfer_target = None
        self.timer = None
        if not self.tried_front_desk:
            self.do_transfer(t, "front_desk")
            return
        end = self.say(t, "transfer_failed")
        self.closing = "transfer_failed"
        self.timer = (end, "agent_hangup", True, "transfer_failed")

    def no_match(self, t):
        if self.step == "anything_else":
            self.enter("menu")
        if self.step_retries >= self.max_retries:
            self.handoff(t, "front_desk")
            return
        self.step_retries += 1
        self.retries += 1
        self.listen(t, "retry_verify" if self.step == "verify" else "retry_menu")

    def wrong_pin(self, t):
        self.keys = ""
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.timer = None
            self.goodbye(t, "verify_failed")
        else:
            self.listen(t, "retry_verify")

    def check_pin(self, t, digits):
        if digits == self.pin:
            self.verified = True
            self.keys = ""
            self.enter("menu")
            self.listen(t, "menu")
        else:
            self.wrong_pin(t)

    def choose(self, t, intent):
        if intent == "hours":
            self.enter("anything_else")
            self.listen(t, "hours")
        else:
            self.timer = None
            self.handoff(t, QUEUES[intent])

    # -- events ----------------------------------------------------------
    def on_input(self, t, ev):
        """A `user` or `dtmf` event while connected and not finished."""
        speech = ev["type"] == "user"
        low = speech and "conf" in ev and ev["conf"] < self.min_conf
        if self.step == "detect":
            if speech and (low or _is_filler(ev["text"])):
                return  # noise or a filler is not the person speaking
            self.amd = "human"
            self.greet(t)
            return
        if self.step not in ("verify", "menu", "anything_else") or self.prompt not in INTERACTIVE:
            return  # nothing is listening (transfer notice, goodbye, ...)
        playing = t < self.prompt_end
        if speech and _is_filler(ev["text"]):
            return
        if playing:
            if low:
                return
            self.interrupts.append({"t": float(t), "prompt": self.prompt})
            self.prompt_end = t
        if low:
            self.no_match(t)
            return
        if self.step == "verify":
            self.verify_input(t, ev)
        elif self.step == "menu":
            intent = _menu_intent(ev["text"]) if speech else MENU_KEYS.get(ev["digit"])
            if intent is None:
                self.no_match(t)
            else:
                self.choose(t, intent)
        else:  # anything_else
            if speech:
                intent = _menu_intent(ev["text"])
                answer = None if intent else _yes_no(ev["text"])
            else:
                intent = MENU_KEYS.get(ev["digit"])
                answer = None
            if intent:
                self.choose(t, intent)
            elif answer == "no":
                self.timer = None
                self.goodbye(t, "completed")
            elif answer == "yes":
                self.enter("menu")
                self.listen(t, "menu")
            else:
                self.no_match(t)

    def verify_input(self, t, ev):
        n = len(self.pin)
        if ev["type"] == "user":
            digits = _spoken_digits(ev["text"], n)
            if not digits:
                self.no_match(t)
                return
            full = digits if len(digits) >= n else self.keys + digits
            if len(full) >= n:
                self.check_pin(t, full)
                return
            self.keys = full            # part of the PIN; wait for the rest
            self.timer = (t + self.no_input, "no_input", False, None)
            return
        d = ev["digit"]
        if d in "ABCD":
            self.no_match(t)
            return
        if d == "*":
            self.keys = ""
        elif d == "#":
            if self.keys:
                self.check_pin(t, self.keys)
                return
            self.no_match(t)
            return
        else:
            self.keys += d
            if len(self.keys) >= len(self.pin):
                self.check_pin(t, self.keys)
                return
        self.timer = (t + self.no_input, "no_input", False, None)

    def on_event(self, lineno, ev):
        t = ev["t"]
        typ = ev["type"]
        if typ == "end":
            self.fire_due(t, at_end=True)
            self.ended = True
            if not self.finished:
                self.finish(t, "incomplete" if self.connected else "no_answer", None)
            return
        if typ == "connect":
            self.connected = True
            self.enter("detect")
            self.timer = (t + self.amd_timeout, "amd_timeout", False, None)
            return
        self.fire_due(t)
        if typ == "transfer":
            if self.finished or self.transfer_target is None:
                self.errors.append((lineno, "stray_transfer"))
                return
            if ev["status"] == "answered":
                self.transferred_to = self.transfer_target
                self.finish(t, "transferred", None)
            else:
                self.transfer_failed(t)
            return
        if self.finished:
            return
        if typ == "hangup":
            self.finish(t, self.closing or "abandoned", "caller")
        elif typ == "amd":
            if self.step == "detect":
                self.amd = ev["result"]
                if ev["result"] == "machine":
                    self.enter("vm")
                    if self.leave_voicemail:
                        self.timer = (t + self.beep_timeout, "beep_timeout", False, None)
                    else:
                        self.actions.append({"t": float(t), "do": "hangup"})
                        self.finish(t, "voicemail_skipped", "agent")
                else:
                    self.greet(t)
        elif typ == "beep":
            if self.step == "vm" and self.timer is not None and self.timer[1] == "beep_timeout":
                self.timer = None
                self.voicemail(t)
        elif typ in ("user", "dtmf"):
            self.on_input(t, ev)


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    last_t = None
    if lines is None:
        lines = []
    elif isinstance(lines, str):
        lines = lines.splitlines()
    for i, raw in enumerate(lines, start=1):
        if isinstance(raw, str):
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            raw = s
        ev, code = _validate(raw)
        if code is None:
            if call.ended:
                code = "after_end"
            elif last_t is not None and ev["t"] < last_t:
                code = "out_of_order"
            elif not call.connected and ev["type"] not in ("connect", "end"):
                code = "before_connect"
            elif call.connected and ev["type"] == "connect":
                code = "dup_connect"
        if code is not None:
            call.errors.append((i, code))
            continue
        last_t = ev["t"]
        call.on_event(i, ev)
    if not call.finished:
        call.finish(last_t, "incomplete" if call.connected else "no_answer", None)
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
        "errors": call.errors,
    }


def _fmt_t(t):
    try:
        return "%.3f" % float(t)
    except (TypeError, ValueError, OverflowError):
        return "-"


def _count(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def _size(v):
    try:
        return len(v or [])
    except TypeError:
        return 0


def _items(v):
    return list(v) if isinstance(v, (list, tuple)) else []


def summary(result: dict) -> str:
    r = result if isinstance(result, dict) else {}
    outcome = r.get("outcome") or "-"
    line = "outcome: %s" % outcome
    if r.get("transferred_to"):
        line += " -> %s" % r["transferred_to"]
    out = ["CALL SUMMARY", line]
    errors = _items(r.get("errors"))
    out.append("amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
        r.get("amd") or "-", "yes" if r.get("verified") else "no",
        _count(r.get("retries")), _size(r.get("interrupts")), len(errors)))
    ended = r.get("ended_at")
    out.append("ended: %s  by: %s" % (_fmt_t(ended) if ended is not None else "-",
                                      r.get("hung_up_by") or "-"))
    rows = []
    for a in _items(r.get("actions")):
        if not isinstance(a, dict):
            continue
        do = str(a.get("do", ""))
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        rows.append((_fmt_t(a.get("t")), do, detail))
    width = max([6] + [len(row[0]) for row in rows])   # times of 100 s and more
    out.append("%*s  %-8s  %s" % (width, "t", "action", "detail"))
    for tt, do, detail in rows:
        out.append(("%*s  %-8s  %s" % (width, tt, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for err in errors:
            if isinstance(err, (list, tuple)) and len(err) == 2:
                out.append("  line %s: %s" % (err[0], err[1]))
            else:
                out.append("  %s" % (err,))
    return "\n".join(out)
