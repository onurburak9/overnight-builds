"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a short text report.
Standard library only.
"""

import copy
import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_KEYS = "0123456789*#"

FILLERS = {
    "uh", "um", "umm", "uhm", "uhh", "hmm", "hm", "mm", "mhm", "mmm", "er", "erm",
    "ah", "oh", "huh", "ok", "okay", "k",
}
DIGIT_WORDS = {
    "zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
# Topic words name what the caller wants; they win over a generic request for
# a person ("someone to help with my bill" is billing). Weak words (menu digits,
# "open") count only when nothing stronger was said.
INTENT_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "invoice", "invoices"},
    "cancel": {"cancel", "cancellation", "cancelling", "canceling", "cancelled", "canceled"},
    "hours": {"hours", "hour"},
}
AGENT_WORDS = {"agent", "representative", "human", "person", "operator", "someone",
               "somebody", "staff"}
WEAK_WORDS = {
    "billing": {"1", "one"}, "cancel": {"2", "two"}, "hours": {"3", "three", "open", "opening"},
    "agent": {"0", "zero"},
}
NEGATORS = {"not", "don't", "dont", "never", "without", "didn't", "doesn't", "won't"}
NEGATION_RESET = {"but", "just", "only", "instead", "rather", "and"}
NEGATION_SPAN = 4
# Leading interjections that are not digits ("oh, one two three four").
PIN_INTERJECTIONS = {"oh", "o"}
DTMF_INTENTS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done", "thanks", "thank"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

# Timers the agent itself drives fire as soon as their time is reached; timers
# that wait for outside input give that input until (and including) the deadline.
AGENT_TIMERS = ("do_transfer", "hangup", "vm_done")


def _r(x):
    return round(float(x), 6)


def _tokens(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _finite_number(x):
    """A real int/float that converts to a finite float (huge ints do not)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(float(x))
    except (OverflowError, ValueError):
        return False


def _valid_t(t):
    return _finite_number(t) and t >= 0


class _Call:
    def __init__(self, p):
        self.p = p
        self.state = "pre"
        self.connected = False
        self.seen_end = False
        self.done = False
        self.last_t = None
        self.timer = None  # (deadline, kind)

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
        self.step_retries = 0
        self.prompt = None
        self.prompt_end = None
        self.wrong_pins = 0
        self.dtmf_buf = ""
        self.closing_outcome = None
        self.transfer_target = None
        self.pending_transfer = None
        self.fallback_used = False
        self.swallow_hash = False  # a '#' right after an auto-submitted keyed PIN

    # ---- bookkeeping -------------------------------------------------
    def enter(self, step):
        if self.step != step:
            self.step = step
            self.step_retries = 0
            if not self.steps or self.steps[-1] != step:
                self.steps.append(step)

    def say(self, t, prompt, length=None):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = _r(t + (self.p["prompt_len"] if length is None else length))

    def finish(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.done = True
        self.state = "done"
        self.timer = None

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(t, outcome, "agent")

    # ---- flow pieces -------------------------------------------------
    def listen(self, t, step, prompt):
        self.enter(step)
        self.state = step
        self.say(t, prompt)
        self.timer = (_r(self.prompt_end + self.p["no_input"]), "no_input")

    def greet(self, t, amd):
        self.amd = amd
        self.dtmf_buf = ""
        self.listen(t, "verify", "greet_verify")

    def machine(self, t):
        self.amd = "machine"
        self.enter("vm")
        if not self.p["leave_voicemail"]:
            self.agent_hangup(t, "voicemail_skipped")
            return
        self.state = "vm_wait"
        self.timer = (_r(t + self.p["beep_timeout"]), "beep_timeout")

    def leave_vm(self, t):
        self.state = "vm_play"
        self.say(t, "voicemail", self.p["vm_len"])
        self.timer = (self.prompt_end, "vm_done")

    def close(self, t, prompt, outcome):
        self.state = "closing"
        self.closing_outcome = outcome
        self.say(t, prompt)
        self.timer = (self.prompt_end, "hangup")

    def start_transfer(self, t, target):
        self.enter("transfer")
        self.state = "transfer_notice"
        self.transfer_target = target
        self.say(t, "transfer_notice")
        self.timer = (self.prompt_end, "do_transfer")

    def do_transfer(self, t, target):
        self.state = "transfer_wait"
        self.transfer_target = target
        self.pending_transfer = target
        self.actions.append({"t": _r(t), "do": "transfer", "to": target})
        self.timer = (_r(t + self.p["transfer_timeout"]), "transfer_timeout")

    def transfer_failed(self, t):
        target = self.pending_transfer
        self.pending_transfer = None
        self.timer = None
        if target != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.do_transfer(t, "front_desk")
        else:
            self.close(t, "transfer_failed", "transfer_failed")

    def fail(self, t):
        """Silence or no match in a listening step: re-prompt or hand off."""
        if self.step == "anything_else":
            self.enter("menu")
        if self.step_retries < self.p["max_retries"]:
            self.step_retries += 1
            self.retries += 1
            prompt = "retry_verify" if self.step == "verify" else "retry_menu"
            self.listen(t, self.step, prompt)
        else:
            self.dtmf_buf = ""
            self.start_transfer(t, "front_desk")

    # ---- timers ------------------------------------------------------
    def advance(self, t, inclusive):
        while self.timer is not None and not self.done:
            deadline, kind = self.timer
            if kind in AGENT_TIMERS or inclusive:
                due = deadline <= t
            else:
                due = deadline < t
            if not due:
                return
            self.timer = None
            self.fire(deadline, kind)

    def fire(self, t, kind):
        if kind == "amd":
            self.greet(t, "unknown")
        elif kind == "beep_timeout":
            self.leave_vm(t)
        elif kind == "vm_done":
            self.agent_hangup(t, "voicemail_left")
        elif kind == "hangup":
            self.agent_hangup(t, self.closing_outcome)
        elif kind == "do_transfer":
            self.do_transfer(t, self.transfer_target)
        elif kind == "transfer_timeout":
            self.transfer_failed(t)
        elif kind == "no_input":
            self.dtmf_buf = ""
            if self.step == "anything_else":
                self.close(t, "goodbye", "completed")
            else:
                self.fail(t)

    # ---- input -------------------------------------------------------
    def on_input(self, t, ev):
        swallow, self.swallow_hash = self.swallow_hash, False
        if swallow and ev["type"] == "dtmf" and ev["digit"] == "#":
            return  # terminator of the PIN just keyed ("1234#"), not a menu key
        during = self.prompt_end is not None and t < self.prompt_end
        if ev["type"] == "user":
            words = _tokens(ev["text"])
            filler = all(w in FILLERS for w in words)
            low = ev.get("conf", 1.0) < self.p["min_conf"]
            if during:
                if filler or low:
                    return
                self.interrupt(t)
            elif filler:
                return
            elif low:
                self.fail(t)
                return
            self.handle_speech(t, words)
        else:
            if during:
                self.interrupt(t)
            self.handle_key(t, ev["digit"])

    def interrupt(self, t):
        self.interrupts.append({"t": _r(t), "prompt": self.prompt})
        self.prompt_end = _r(t)

    def handle_speech(self, t, words):
        if self.step == "verify":
            digits = self.spoken_digits(words)
            lead = 0
            while lead < len(words) and words[lead] in PIN_INTERJECTIONS:
                lead += 1
            if lead and digits != self.p["pin"]:
                trimmed = self.spoken_digits(words[lead:])
                if trimmed == self.p["pin"]:
                    digits = trimmed
            self.dtmf_buf = ""
            if not digits:
                self.fail(t)
            else:
                self.pin_attempt(t, digits)
            return
        intent = self.match_intent(words)
        if intent:
            self.choose(t, intent)
        elif self.step == "anything_else" and any(w in NO_WORDS for w in words):
            self.close(t, "goodbye", "completed")
        elif self.step == "anything_else" and any(w in YES_WORDS for w in words):
            self.listen(t, "menu", "menu")
        else:
            self.fail(t)

    def handle_key(self, t, key):
        if self.step == "verify":
            if key == "*":
                self.dtmf_buf = ""
                self.timer = (_r(max(t, self.prompt_end) + self.p["no_input"]), "no_input")
            elif key == "#":
                buf, self.dtmf_buf = self.dtmf_buf, ""
                if buf:
                    self.pin_attempt(t, buf)
                else:
                    self.fail(t)
            else:
                self.dtmf_buf += key
                if len(self.dtmf_buf) >= max(len(self.p["pin"]), 1):
                    buf, self.dtmf_buf = self.dtmf_buf, ""
                    self.pin_attempt(t, buf)
                    self.swallow_hash = not self.done
                else:
                    self.timer = (_r(max(t, self.prompt_end) + self.p["no_input"]),
                                  "no_input")
            return
        intent = DTMF_INTENTS.get(key)
        if intent:
            self.choose(t, intent)
        else:
            self.fail(t)

    @staticmethod
    def spoken_digits(words):
        digits = ""
        for w in words:
            if w.isdigit():
                digits += w
            elif w in DIGIT_WORDS:
                digits += DIGIT_WORDS[w]
        return digits

    @staticmethod
    def match_intent(words):
        """Topic word > request for a person > weak word; a match just after a
        negator ("don't want to cancel") is used only if nothing else matched."""
        found = {}  # (negated, rank) -> first intent
        left = 0
        for w in words:
            if w in NEGATORS:
                left = NEGATION_SPAN
                continue
            if w in NEGATION_RESET:
                left = 0
                continue
            negated = left > 0
            if left:
                left -= 1
            for intent, vocab in INTENT_WORDS.items():
                if w in vocab:
                    found.setdefault((negated, 0), intent)
            if w in AGENT_WORDS:
                found.setdefault((negated, 1), "agent")
            for intent, vocab in WEAK_WORDS.items():
                if w in vocab:
                    found.setdefault((negated, 2), intent)
        for key in sorted(found):
            return found[key]
        return None

    def pin_attempt(self, t, digits):
        if digits == self.p["pin"]:
            self.verified = True
            self.listen(t, "menu", "menu")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.close(t, "goodbye", "verify_failed")
        else:
            # A wrong PIN is not silence or a no-match: it has its own limit
            # ("three wrong PINs end the call") and does not use max_retries.
            self.retries += 1
            self.listen(t, "verify", "retry_verify")

    def choose(self, t, intent):
        if intent == "hours":
            self.listen(t, "anything_else", "hours")
        else:
            self.start_transfer(t, QUEUES[intent])

    # ---- events ------------------------------------------------------
    def dispatch(self, t, ev):
        typ = ev["type"]
        if typ == "end":
            self.seen_end = True
            if self.connected:
                self.advance(t, inclusive=True)
            if not self.done:
                self.finish(t, "incomplete" if self.connected else "no_answer", None)
            return
        if typ == "connect":
            self.connected = True
            self.state = "detect"
            self.enter("detect")
            self.timer = (_r(t + self.p["amd_timeout"]), "amd")
            return
        if self.done:
            return
        if typ == "hangup":
            outcome = self.closing_outcome if self.state == "closing" else "abandoned"
            self.finish(t, outcome, "caller")
            return
        st = self.state
        if st == "detect":
            if typ == "amd":
                if ev["result"] == "machine":
                    self.machine(t)
                else:
                    self.greet(t, ev["result"])
            elif typ == "dtmf" or ev.get("conf", 1.0) >= self.p["min_conf"]:
                self.greet(t, "human")
        elif st == "vm_wait":
            if typ == "beep":
                self.leave_vm(t)
        elif st in ("verify", "menu", "anything_else"):
            if typ in ("user", "dtmf"):
                self.on_input(t, ev)
        elif st == "transfer_wait" and typ == "transfer":
            if ev["status"] == "answered":
                self.transferred_to = self.pending_transfer
                self.pending_transfer = None
                self.finish(t, "transferred", None)
            else:
                self.transfer_failed(t)

    def feed(self, lineno, raw):
        if not isinstance(raw, str):
            self.errors.append((lineno, "bad_json"))
            return
        s = raw.strip()
        if not s or s.startswith("#"):
            return
        try:
            ev = json.loads(s)
        except (ValueError, RecursionError):
            self.errors.append((lineno, "bad_json"))
            return
        if not isinstance(ev, dict):
            self.errors.append((lineno, "bad_json"))
            return
        code = self.validate(ev)
        if code:
            self.errors.append((lineno, code))
            return
        t = float(ev["t"])
        if self.seen_end:
            self.errors.append((lineno, "after_end"))
            return
        if self.last_t is not None and t < self.last_t:
            self.errors.append((lineno, "out_of_order"))
            return
        typ = ev["type"]
        if not self.connected and typ not in ("connect", "end"):
            self.errors.append((lineno, "before_connect"))
            return
        if typ == "connect" and self.connected:
            self.errors.append((lineno, "dup_connect"))
            return
        snap = None
        if typ == "transfer" and self.connected and not self.done:
            # Whether a transfer is expected depends on timers up to t, but a
            # rejected line must leave the call untouched: snapshot first.
            snap = copy.deepcopy(self.__dict__)
        if self.connected and not self.done:
            self.advance(t, inclusive=False)
        if typ == "transfer" and self.pending_transfer is None:
            if snap is not None:
                self.__dict__.clear()
                self.__dict__.update(snap)
            self.errors.append((lineno, "stray_transfer"))
            return
        self.last_t = t
        self.dispatch(t, ev)

    @staticmethod
    def validate(ev):
        if "t" not in ev or not _valid_t(ev["t"]):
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
            if "conf" in ev:
                c = ev["conf"]
                if not _finite_number(c) or c < 0 or c > 1:
                    return "bad_field"
        elif typ == "dtmf":
            d = ev.get("digit")
            if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 9:
                ev["digit"] = str(d)
            elif not (isinstance(d, str) and len(d) == 1 and d in DTMF_KEYS):
                return "bad_field"
        elif typ == "transfer":
            if ev.get("status") not in TRANSFER_STATUSES:
                return "bad_field"
        return None

    def result(self):
        if not self.done:
            # Log stopped without an `end` event.
            self.outcome = "incomplete" if self.connected else "no_answer"
            self.ended_at = self.last_t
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
        "amd_timeout": float(amd_timeout), "beep_timeout": float(beep_timeout),
        "no_input": float(no_input), "max_retries": int(max_retries),
        "min_conf": float(min_conf), "prompt_len": float(prompt_len),
        "vm_len": float(vm_len), "transfer_timeout": float(transfer_timeout),
        "pin": str(pin), "leave_voicemail": bool(leave_voicemail),
    }
    call = _Call(params)
    if isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    try:
        items = list(lines)
    except TypeError:
        items = []
    for i, raw in enumerate(items, start=1):
        call.feed(i, raw)
    return call.result()


def _fmt_t(t):
    return "-" if t is None else "%.3f" % t


def summary(result: dict) -> str:
    outcome = result.get("outcome") or "-"
    if result.get("transferred_to"):
        outcome += " -> " + str(result["transferred_to"])
    out = ["CALL SUMMARY", "outcome: " + outcome]
    out.append("amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
        result.get("amd") or "-",
        "yes" if result.get("verified") else "no",
        result.get("retries", 0),
        len(result.get("interrupts", [])),
        len(result.get("errors", [])),
    ))
    out.append("ended: %s  by: %s" % (_fmt_t(result.get("ended_at")),
                                      result.get("hung_up_by") or "-"))
    out.append("     t  action    detail")
    for a in result.get("actions", []):
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%6.3f  %-8s  %s" % (a.get("t", 0.0), do, detail)).rstrip())
    errors = result.get("errors", [])
    if errors:
        out.append("errors:")
        for lineno, code in errors:
            out.append("  line %d: %s" % (lineno, code))
    return "\n".join(out)
