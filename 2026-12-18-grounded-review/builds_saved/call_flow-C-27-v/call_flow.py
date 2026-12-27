"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a short text report.

Timing model
------------
Events are replayed in log order.  The agent has at most one pending timer
(AMD timeout, beep timeout, no-input timeout, end of a prompt that leads to a
transfer or hang-up, transfer timeout).  Before an event at time ``t`` is
handled, every timer that is due fires first:

* "wait" timers (timeouts) fire only if their deadline is strictly before
  ``t`` - an event arriving exactly at the deadline still counts;
* "action" timers (the agent's own scheduled transfer / hang-up) fire if their
  deadline is at or before ``t``;
* the ``end`` event fires every timer due at or before its ``t``.
"""

import json
import math

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

# Prompts the caller may talk over.  Notices, goodbyes and the voicemail are not.
INTERRUPTIBLE = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")

FILLER_WORDS = {"uh", "uhh", "um", "umm", "er", "erm", "ah", "hmm", "mm", "mhm",
                "ok", "okay", "huh"}
DIGIT_WORDS = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
               "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
TEEN_WORDS = {"ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
              "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18",
              "nineteen": "19"}
TENS_WORDS = {"twenty": "2", "thirty": "3", "forty": "4", "fifty": "5", "sixty": "6",
              "seventy": "7", "eighty": "8", "ninety": "9"}
# Common ASR mis-hearings of digit words.  Used only when the strict reading
# does not give a PIN-length number ("one two three for").
DIGIT_HOMOPHONES = {"for": "4", "fore": "4", "to": "2", "too": "2", "won": "1", "ate": "8"}

MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
# Speech intents, strongest first.  A specific request (billing, cancel,
# hours) beats a request for a person, which beats a weak hours word such as
# "open" ("I want to open a billing dispute" is billing).
STRONG_INTENT_WORDS = {
    "billing": "billing", "bill": "billing", "bills": "billing", "payment": "billing",
    "payments": "billing", "pay": "billing", "invoice": "billing", "charge": "billing",
    "charges": "billing",
    "cancel": "cancel", "cancellation": "cancel", "cancelling": "cancel",
    "canceling": "cancel", "unsubscribe": "cancel",
    "hours": "hours",
}
AGENT_WORDS = {"agent", "representative", "rep", "person", "human", "operator", "someone"}
WEAK_HOURS_WORDS = {"open", "opening", "closing"}
# Spoken key numbers count only when the caller says little else
# ("one", "press two", "option zero please"), never inside a sentence
# ("yes, one more thing").
NUMBER_INTENTS = {"one": "billing", "1": "billing", "two": "cancel", "2": "cancel",
                  "three": "hours", "3": "hours", "zero": "agent", "0": "agent"}
NUMBER_CONTEXT = {"press", "pressing", "option", "number", "choose", "select", "pick",
                  "please", "the", "key", "i", "want"}
# Negator -> how many following words (same clause) it negates.  A bare "no"
# only negates the next word, since ASR often drops the comma in "no, cancel".
NEGATORS = {"not": 4, "dont": 4, "never": 4, "without": 4, "nor": 4, "neither": 4,
            "nothing": 3, "no": 1}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "menu", "more"}
NO_WORDS = {"no", "nope", "nothing", "bye", "goodbye", "done", "nah"}
NO_PHRASES = ("thats all", "that is all", "thats it", "that is it", "no thanks",
              "im good", "im done", "all set")
THANKS_WORDS = {"thanks", "thank", "thankyou", "cheers"}

MAX_PIN_FAILS = 3


def _r(x):
    """Round a computed time so that sums like 3.5 + 2.0 compare exactly."""
    return round(float(x), 9)


CLAUSE_BREAKS = ",.;:!?"


def _clauses(text):
    """Split text into clauses (on , . ; : ! ?) of lower-case words."""
    text = text.lower().replace("'", "").replace("\u2019", "")
    marked = "".join("|" if ch in CLAUSE_BREAKS else (ch if ch.isalnum() else " ")
                     for ch in text)
    return [c.split() for c in marked.split("|") if c.split()]


def _words(text):
    return [w for c in _clauses(text) for w in c]


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _finite(v):
    """math.isfinite that treats ints too large for a float as not finite."""
    try:
        return math.isfinite(v)
    except (OverflowError, TypeError, ValueError):
        return False


def _spoken_digits(words, homophones=False):
    """Read the digits in a spoken utterance ("twelve thirty four" -> "1234")."""
    out = []
    i = 0
    while i < len(words):
        w = words[i]
        if w.isdigit():
            out.append(w)
        elif w in DIGIT_WORDS:
            out.append(DIGIT_WORDS[w])
        elif w in TEEN_WORDS:
            out.append(TEEN_WORDS[w])
        elif w in TENS_WORDS:
            nxt = words[i + 1] if i + 1 < len(words) else None
            unit = DIGIT_WORDS.get(nxt) if nxt not in (None, "zero", "oh") else None
            if unit is None and homophones and nxt in DIGIT_HOMOPHONES:
                unit = DIGIT_HOMOPHONES[nxt]
            if unit is not None:
                out.append(TENS_WORDS[w] + unit)
                i += 1
            else:
                out.append(TENS_WORDS[w] + "0")
        elif homophones and w in DIGIT_HOMOPHONES:
            out.append(DIGIT_HOMOPHONES[w])
        i += 1
    return "".join(out)


def _validate(ev):
    """Return an error code for a structurally bad event, or None."""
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
        if "conf" in ev and ev["conf"] is not None:
            c = ev["conf"]
            if not _is_number(c) or not _finite(c) or c < 0 or c > 1:
                return "bad_field"
    elif typ == "dtmf":
        d = ev.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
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
        self.leave_voicemail = bool(leave_voicemail)

        self.connected = False
        self.over = False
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
        self.prompt = None          # id of the prompt being played
        self.prompt_end = None      # when it stops playing
        self.timer = None           # (deadline, kind, name)
        self.pending_outcome = None  # outcome decided, agent hang-up scheduled
        self.step_retries = 0
        self.pin_fails = 0
        self.dtmf_buf = ""
        self.vm_started = False
        self.early_beep = False     # a beep heard before the AMD result
        self.transfer_target = None
        self.transfer_waiting = False
        self.tried_fallback = False

    # ----- bookkeeping -------------------------------------------------
    def enter(self, step):
        if step != self.step:
            self.step_retries = 0
        self.step = step
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def say(self, t, prompt, length=None):
        length = self.prompt_len if length is None else length
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = _r(t + length)

    def ask(self, t, prompt):
        """Say a prompt that expects an answer and start the no-input timer."""
        self.say(t, prompt)
        self.dtmf_buf = ""
        self.timer = (_r(self.prompt_end + self.no_input), "wait", "no_input")

    def stop_prompt(self):
        self.prompt = None
        self.prompt_end = None

    def finish(self, t, outcome, by):
        self.over = True
        self.outcome = outcome
        self.ended_at = t
        self.hung_up_by = by
        self.timer = None
        self.transfer_waiting = False
        self.stop_prompt()

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": t, "do": "hangup"})
        self.finish(t, outcome, "agent")

    def say_then_hangup(self, t, prompt, outcome, length=None):
        self.say(t, prompt, length)
        self.pending_outcome = outcome
        self.timer = (self.prompt_end, "action", "hangup")

    def playing(self, t):
        return self.prompt is not None and self.prompt_end is not None and t < self.prompt_end

    # ----- timers ------------------------------------------------------
    def advance(self, t, inclusive=False):
        while self.timer is not None and not self.over:
            deadline, kind, name = self.timer
            due = deadline <= t if (inclusive or kind == "action") else deadline < t
            if not due:
                break
            self.timer = None
            self.on_timer(deadline, name)

    def on_timer(self, t, name):
        if name == "amd":
            self.amd = "unknown"
            self.greet(t)
        elif name == "beep":
            self.start_voicemail(t)
        elif name == "hangup":
            outcome = self.pending_outcome
            self.pending_outcome = None
            self.agent_hangup(t, outcome)
        elif name == "transfer":
            self.do_transfer(t, self.transfer_target)
        elif name == "transfer_timeout":
            self.transfer_result(t, "no_answer")
        elif name == "no_input":
            self.stop_prompt()
            if self.step == "verify" and self.dtmf_buf:
                self.verify_attempt(t, self.dtmf_buf)
            else:
                # silence after any prompt, "anything else?" included: re-prompt
                self.no_match(t)

    # ----- flow --------------------------------------------------------
    def greet(self, t):
        self.enter("verify")
        self.ask(t, "greet_verify")

    def start_voicemail(self, t):
        self.vm_started = True
        self.say_then_hangup(t, "voicemail", "voicemail_left", self.vm_len)

    def handoff(self, t, target):
        self.enter("transfer")
        self.dtmf_buf = ""
        self.say(t, "transfer_notice")
        self.transfer_target = target
        self.timer = (self.prompt_end, "action", "transfer")

    def do_transfer(self, t, target):
        self.stop_prompt()
        self.transfer_target = target
        self.transfer_waiting = True
        self.actions.append({"t": t, "do": "transfer", "to": target})
        self.timer = (_r(t + self.transfer_timeout), "wait", "transfer_timeout")

    def transfer_result(self, t, status):
        self.transfer_waiting = False
        self.timer = None
        if status == "answered":
            self.transferred_to = self.transfer_target
            self.finish(t, "transferred", None)
            return
        if self.transfer_target != "front_desk" and not self.tried_fallback:
            self.tried_fallback = True
            self.do_transfer(t, "front_desk")
            return
        self.say_then_hangup(t, "transfer_failed", "transfer_failed")

    def no_match(self, t):
        """Silence or an answer we could not use: re-prompt or hand off."""
        if self.step_retries >= self.max_retries:
            self.handoff(t, "front_desk")
            return
        self.step_retries += 1
        self.retries += 1
        if self.step == "verify":
            self.ask(t, "retry_verify")
        else:
            # menu, or a no-match after "anything else?" -> back to the menu
            if self.step != "menu":
                kept = self.step_retries
                self.enter("menu")
                self.step_retries = kept
            self.ask(t, "retry_menu")

    def verify_attempt(self, t, digits):
        self.dtmf_buf = ""
        if digits == self.pin:
            self.verified = True
            self.enter("menu")
            self.ask(t, "menu")
            return
        if len(digits) != len(self.pin):
            # not a PIN at all (a partial or too many digits): a no-match
            self.no_match(t)
            return
        self.pin_fails += 1
        if self.pin_fails >= MAX_PIN_FAILS:
            self.say_then_hangup(t, "goodbye", "verify_failed")
            return
        # a wrong PIN is re-prompted like any other answer we could not use,
        # so it counts toward max_retries (the third wrong PIN always ends it)
        self.no_match(t)

    def choose(self, t, intent):
        if intent == "hours":
            self.enter("anything_else")
            self.ask(t, "hours")
        else:
            self.handoff(t, QUEUES[intent])

    # ----- input -------------------------------------------------------
    def speech_intent(self, clauses):
        """Pick the menu intent of an utterance, or None.

        Negated words ("not cancel", "nothing about my bill") are skipped.
        Specific requests beat a request for a person, which beats a weak
        hours word; spoken key numbers count only in a bare answer.
        """
        live = []
        for words in clauses:
            neg_until = -1
            for i, w in enumerate(words):
                if w in NEGATORS:
                    neg_until = max(neg_until, i + NEGATORS[w])
                    continue
                if i <= neg_until:
                    continue
                live.append(w)
        for w in live:
            if w in STRONG_INTENT_WORDS:
                return STRONG_INTENT_WORDS[w]
        if any(w in AGENT_WORDS for w in live):
            return "agent"
        if any(w in WEAK_HOURS_WORDS for w in live):
            return "hours"
        words = [w for c in clauses for w in c]
        nums = [w for w in words if w in NUMBER_INTENTS]
        if len(nums) == 1 and all(w in NUMBER_INTENTS or w in NUMBER_CONTEXT
                                  or w in FILLER_WORDS for w in words):
            return NUMBER_INTENTS[nums[0]]
        return None

    def on_input(self, t, kind, value, conf=None):
        """kind: 'speech' (value = text) or 'dtmf' (value = digit)."""
        step = self.step
        if self.pending_outcome is not None:
            return  # goodbye is playing; the agent is about to hang up
        if step not in ("verify", "menu", "anything_else"):
            return  # nobody is listening (notice, goodbye, transfer, ...)
        clauses = _clauses(value) if kind == "speech" else None
        words = [w for c in clauses for w in c] if kind == "speech" else None
        if kind == "speech":
            noise = not words or all(w in FILLER_WORDS for w in words)
            low = conf is not None and conf < self.min_conf
            if noise:
                return  # fillers never count, during or after a prompt
            if self.playing(t):
                if low:
                    return  # low-confidence speech does not barge in
                if self.prompt not in INTERRUPTIBLE:
                    return
                self.interrupts.append({"t": t, "prompt": self.prompt})
            elif self.prompt is not None and self.prompt not in INTERRUPTIBLE:
                return
            self.stop_prompt()
            if low:
                self.no_match(t)
                return
        else:
            if self.playing(t):
                if self.prompt not in INTERRUPTIBLE:
                    return
                self.interrupts.append({"t": t, "prompt": self.prompt})
            self.stop_prompt()

        if step == "verify":
            if kind == "speech":
                self.dtmf_buf = ""
                digits = _spoken_digits(words)
                if len(digits) != len(self.pin):
                    loose = _spoken_digits(words, homophones=True)
                    if len(loose) == len(self.pin):
                        digits = loose
                if digits:
                    self.verify_attempt(t, digits)
                else:
                    self.no_match(t)
            else:
                if value == "*":
                    self.dtmf_buf = ""
                elif value == "#":
                    buf = self.dtmf_buf
                    if buf:
                        self.verify_attempt(t, buf)
                    else:
                        self.no_match(t)
                    return
                else:
                    self.dtmf_buf += value
                    if len(self.dtmf_buf) >= len(self.pin):
                        self.verify_attempt(t, self.dtmf_buf)
                        return
                # wait for more digits
                self.timer = (_r(t + self.no_input), "wait", "no_input")
            return

        # menu / anything_else
        if kind == "dtmf":
            intent = MENU_KEYS.get(value)
        else:
            intent = self.speech_intent(clauses)
        if intent is not None:
            self.choose(t, intent)
            return
        if step == "anything_else" and kind == "speech":
            joined = " ".join(words)
            if any(w in NO_WORDS for w in words) or any(p in joined for p in NO_PHRASES):
                self.say_then_hangup(t, "goodbye", "completed")
                return
            if any(w in YES_WORDS for w in words):
                self.enter("menu")
                self.ask(t, "menu")
                return
            if any(w in THANKS_WORDS for w in words) or "thank you" in joined:
                self.say_then_hangup(t, "goodbye", "completed")
                return
        self.no_match(t)

    # ----- events ------------------------------------------------------
    def on_event(self, ev):
        """Handle an in-order, well-formed event.  Return an error code or None."""
        t = float(ev["t"])
        typ = ev["type"]
        if typ == "connect":
            if self.connected:
                self.advance(t)
                return "dup_connect"
            self.connected = True
            self.enter("detect")
            self.timer = (_r(t + self.amd_timeout), "wait", "amd")
            return None
        if not self.connected:
            return "before_connect"
        self.advance(t)
        if typ == "transfer":
            if not self.transfer_waiting or self.over:
                return "stray_transfer"
            self.transfer_result(t, ev["status"])
            return None
        if self.over:
            return None
        if typ == "hangup":
            outcome = self.pending_outcome or "abandoned"
            if self.prompt == "voicemail":
                outcome = "abandoned"  # cut off before the voicemail was left
            self.pending_outcome = None
            self.finish(t, outcome, "caller")
            return None
        if self.step == "detect":
            if typ == "amd":
                self.amd = ev["result"]
                self.timer = None
                if ev["result"] == "machine":
                    if not self.leave_voicemail:
                        self.agent_hangup(t, "voicemail_skipped")
                    elif self.early_beep:
                        self.enter("vm")
                        self.start_voicemail(t)  # the beep already sounded
                    else:
                        self.enter("vm")
                        self.timer = (_r(t + self.beep_timeout), "wait", "beep")
                else:
                    self.greet(t)
            elif typ == "beep":
                self.early_beep = True
            elif typ in ("user", "dtmf"):
                if typ == "user":
                    words = _words(ev["text"])
                    conf = ev.get("conf")
                    if not words or all(w in FILLER_WORDS for w in words):
                        return None  # noise is not "the person speaks first"
                    if conf is not None and conf < self.min_conf:
                        return None
                self.amd = "human"
                self.timer = None
                self.greet(t)
            return None
        if self.step == "vm":
            if typ == "beep" and not self.vm_started:
                self.timer = None
                self.start_voicemail(t)
            return None
        if typ == "user":
            self.on_input(t, "speech", ev["text"], ev.get("conf"))
        elif typ == "dtmf":
            self.on_input(t, "dtmf", ev["digit"])
        return None

    def on_end(self, t):
        if not self.connected:
            self.outcome = "no_answer"
            self.ended_at = t
            return
        self.advance(t, inclusive=True)
        if not self.over:
            self.finish(t, "incomplete", None)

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
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except TypeError:
        lines = []

    last_t = None
    ended = False
    end_t = None
    for n, raw in enumerate(lines, start=1):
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
        code = _validate(ev)
        if code:
            errors.append((n, code))
            continue
        if ended:
            errors.append((n, "after_end"))
            continue
        t = float(ev["t"])
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        last_t = t
        if ev["type"] == "end":
            ended = True
            end_t = t
            call.on_end(t)
            continue
        code = call.on_event(ev)
        if code:
            errors.append((n, code))

    if not ended:
        if not call.connected:
            call.outcome = "no_answer"
            call.ended_at = last_t
        elif not call.over:
            call.finish(last_t, "incomplete", None)
    return call.result(errors)


def _fmt_t(t):
    return "-" if t is None else "%.3f" % t


def summary(result: dict) -> str:
    """Render a run_call result as the CALL SUMMARY text."""
    r = result or {}
    outcome = r.get("outcome") or "-"
    line1 = "outcome: %s" % outcome
    if r.get("transferred_to"):
        line1 += " -> %s" % r["transferred_to"]
    verified = r.get("verified")
    vtxt = "-" if verified is None else ("yes" if verified else "no")
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        line1,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            r.get("amd") or "-", vtxt, r.get("retries", 0) or 0,
            len(r.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"),
    ]
    actions = r.get("actions") or []
    times = [("%.3f" % a.get("t")) if _is_number(a.get("t")) else "-" for a in actions]
    width = max([6] + [len(x) for x in times])  # keep columns aligned at t >= 100
    out.append("%s  action    detail" % "t".rjust(width))
    for a, tt in zip(actions, times):
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%s  %-8s  %s" % (tt.rjust(width), do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for n, code in errors:
            out.append("  line %s: %s" % (n, code))
    return "\n".join(out)
