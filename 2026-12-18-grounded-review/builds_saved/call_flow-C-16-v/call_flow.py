"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a fixed-layout text report.

Timing model
------------
Events are processed in log order. The agent's own timers (AMD timeout, beep
timeout, end of a prompt, no-input timeout, transfer timeout, scheduled hangup)
fire before an event whose time is strictly later than the timer's deadline.
An event at exactly a deadline wins the tie ("up to" is inclusive), except
``end``: timers due at or before the end of the log fire first. Timers never
fire past the last event of the log: when the log ends before the call does,
the outcome is ``incomplete``.
"""

import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

# Prompts the caller may talk over (barge-in). Others play to the end.
INTERRUPTIBLE = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")

FILLER_WORDS = {"uh", "um", "uhm", "umm", "er", "erm", "ah", "hm", "hmm", "mm",
                "mhm", "huh", "ok", "okay"}

DIGIT_WORDS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2",
               "three": "3", "four": "4", "five": "5", "six": "6",
               "seven": "7", "eight": "8", "nine": "9"}

MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
MENU_WORDS = {
    "billing": "billing", "bill": "billing", "bills": "billing",
    "payment": "billing", "payments": "billing", "invoice": "billing",
    "cancel": "cancel", "cancellation": "cancel", "cancelling": "cancel",
    "canceling": "cancel",
    "hours": "hours", "hour": "hours", "open": "hours", "opening": "hours",
    "agent": "agent", "representative": "agent", "operator": "agent",
    "human": "agent", "person": "agent", "someone": "agent",
}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "menu", "please"}
NO_WORDS = {"no", "nope", "nothing", "bye", "goodbye", "done", "thanks", "thank"}

WRONG_PIN_LIMIT = 3


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(float(x))
    except (OverflowError, ValueError):
        return False


def _r(x):
    return round(float(x), 9)


def _tokens(text):
    return re.findall(r"[a-z0-9']+", text.lower())


# "oh" / "o" mean zero only inside a run of other digits ("one oh two three").
ZERO_ALIASES = ("oh", "o")


def _digit_runs(toks):
    """Return the runs of consecutive digit tokens in an utterance, as strings.

    Numerals and digit words count; "oh"/"o" count as 0 only next to another
    digit token, so "oh my pin is 1234" gives ["1234"], not ["01234"].
    """
    kinds = []
    for w in toks:
        if w.isdigit():
            kinds.append(w)
        elif w in DIGIT_WORDS and w not in ZERO_ALIASES:
            kinds.append(DIGIT_WORDS[w])
        elif w in ZERO_ALIASES:
            kinds.append("?")
        else:
            kinds.append(None)
    runs, cur = [], []
    for k in kinds + [None]:
        if k is None:
            if any(x != "?" for x in cur):
                runs.append("".join("0" if x == "?" else x for x in cur))
            cur = []
        else:
            cur.append(k)
    return runs


def _validate_fields(ev):
    """Return True if the type-specific fields of a parsed event are valid."""
    typ = ev["type"]
    if typ == "amd":
        return ev.get("result") in AMD_RESULTS
    if typ == "user":
        if not isinstance(ev.get("text"), str):
            return False
        if "conf" in ev:
            c = ev["conf"]
            return _num(c) and 0.0 <= c <= 1.0
        return True
    if typ == "dtmf":
        d = ev.get("digit")
        return isinstance(d, str) and len(d) == 1 and d in DTMF_DIGITS
    if typ == "transfer":
        return ev.get("status") in TRANSFER_STATUSES
    return True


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

        self.phase = "pre_connect"
        self.connected = False
        self.ended = False            # an `end` event was seen
        self.last_t = None            # time of the last accepted event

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

        self.deadline = None          # single pending agent timer
        self.timer = None             # what the timer does when it fires
        self.prompt = None            # prompt currently playing (or last played)
        self.playing_until = None     # when the current prompt finishes
        self.step_retries = 0         # silence / no-match re-prompts in this step
        self.wrong_pins = 0
        self.digits = ""              # keyed PIN digits so far
        self.transfer_target = None
        self.fallback_used = False
        self.pending_outcome = None   # outcome decided, hangup still to come

    # ----- bookkeeping -------------------------------------------------
    def enter(self, step):
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def set_timer(self, at, kind):
        self.deadline = _r(at)
        self.timer = kind

    def clear_timer(self):
        self.deadline = None
        self.timer = None

    def say(self, t, prompt):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.playing_until = _r(t + self.prompt_len)
        if prompt.startswith("retry_"):
            self.retries += 1

    def listen(self, t, prompt):
        """Say an interruptible prompt and wait for input afterwards."""
        self.say(t, prompt)
        self.digits = ""
        self.set_timer(self.playing_until + self.no_input, "no_input")

    def finish(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.phase = "done"
        self.clear_timer()
        self.playing_until = None

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(t, outcome, "agent")

    def close(self, t, prompt, outcome):
        """Say a final prompt, then hang up when it ends."""
        self.say(t, prompt)
        self.pending_outcome = outcome
        self.phase = "closing"
        self.set_timer(self.playing_until, "hangup")

    # ----- flow --------------------------------------------------------
    def start_verify(self, t):
        self.phase = "verify"
        self.enter("verify")
        self.step_retries = 0
        self.listen(t, "greet_verify")

    def start_menu(self, t, prompt="menu"):
        self.phase = "menu"
        self.enter("menu")
        if prompt == "menu":
            self.step_retries = 0
        self.listen(t, prompt)

    def start_machine(self, t, beep_heard):
        self.amd = "machine"
        self.phase = "vm"
        self.enter("vm")
        if not self.leave_voicemail:
            self.agent_hangup(t, "voicemail_skipped")
        elif beep_heard:
            self.play_voicemail(t)
        else:
            self.set_timer(t + self.beep_timeout, "beep_timeout")

    def play_voicemail(self, t):
        self.say(t, "voicemail")
        self.phase = "vm_playing"
        self.set_timer(t + self.vm_len, "vm_done")

    def start_transfer(self, t, queue):
        self.phase = "notice"
        self.enter("transfer")
        self.transfer_target = queue
        self.say(t, "transfer_notice")
        self.set_timer(self.playing_until, "transfer_start")

    def do_transfer(self, t, queue):
        self.transfer_target = queue
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.phase = "transfer_wait"
        self.set_timer(t + self.transfer_timeout, "transfer_timeout")

    def transfer_failed(self, t):
        if self.transfer_target != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.do_transfer(t, "front_desk")
        else:
            self.close(t, "transfer_failed", "transfer_failed")

    def no_response(self, t, silence=False):
        """Silence or no match in verify/menu/anything_else."""
        if self.step_retries >= self.max_retries:
            self.start_transfer(t, "front_desk")
            return
        self.step_retries += 1
        if self.phase == "verify":
            self.listen(t, "retry_verify")
        else:
            self.start_menu(t, "retry_menu")

    def check_pin(self, t, entered):
        self.digits = ""
        if entered == self.pin:
            self.verified = True
            self.start_menu(t)
            return
        self.wrong_pins += 1
        if self.wrong_pins >= WRONG_PIN_LIMIT:
            self.close(t, "goodbye", "verify_failed")
        else:
            self.listen(t, "retry_verify")

    def choose(self, t, choice):
        if choice == "hours":
            self.phase = "anything_else"
            self.say(t, "hours")
            self.enter("anything_else")
            self.step_retries = 0
            self.set_timer(self.playing_until + self.no_input, "no_input")
        else:
            self.start_transfer(t, QUEUES[choice])

    # ----- input -------------------------------------------------------
    def counts_as_speech(self, ev):
        conf = ev.get("conf", 1.0)
        if conf < self.min_conf:
            return False
        toks = _tokens(ev["text"])
        return bool(toks) and not all(w in FILLER_WORDS for w in toks)

    def barge_in(self, t):
        if (self.prompt in INTERRUPTIBLE and self.playing_until is not None
                and t < self.playing_until):
            self.interrupts.append({"t": t, "prompt": self.prompt})
            self.playing_until = t

    def on_input(self, t, ev):
        if ev["type"] == "user" and not self.counts_as_speech(ev):
            return
        self.barge_in(t)
        if self.phase == "verify":
            self.verify_input(t, ev)
        else:
            self.menu_input(t, ev)

    def verify_input(self, t, ev):
        if ev["type"] == "dtmf":
            d = ev["digit"]
            if d == "*":
                self.digits = ""
            elif d == "#":
                if self.digits:
                    self.check_pin(t, self.digits)
                    return
                self.no_response(t)
                return
            else:
                self.digits += d
                if len(self.digits) >= len(self.pin):
                    self.check_pin(t, self.digits)
                    return
            self.set_timer(t + self.no_input, "no_input")
            return
        # A spoken PIN attempt is a run of at least len(pin) digits; the last
        # such run counts ("1243, sorry, 1234"). Fewer digits, or digits
        # scattered through a sentence ("I have 2 questions"), is no match.
        attempts = [r for r in _digit_runs(_tokens(ev["text"])) if len(r) >= len(self.pin)]
        if attempts:
            self.check_pin(t, attempts[-1])
        else:
            self.no_response(t)

    def menu_input(self, t, ev):
        choice = None
        if ev["type"] == "dtmf":
            choice = MENU_KEYS.get(ev["digit"])
        else:
            toks = _tokens(ev["text"])
            for w in toks:
                if w in MENU_WORDS:
                    choice = MENU_WORDS[w]
                    break
            if choice is None:
                digits = "".join(_digit_runs(toks))
                if len(digits) == 1:
                    choice = MENU_KEYS.get(digits)
            if choice is None and self.phase == "anything_else":
                words = set(toks)
                if words & NO_WORDS or "that's" in words or "all" in words:
                    self.close(t, "goodbye", "completed")
                    return
                if words & YES_WORDS:
                    self.start_menu(t)
                    return
        if choice is None:
            self.no_response(t)
        else:
            self.choose(t, choice)

    # ----- timers ------------------------------------------------------
    def fire(self):
        t, kind = self.deadline, self.timer
        self.clear_timer()
        if kind == "amd_timeout":
            self.amd = "unknown"
            self.start_verify(t)
        elif kind == "beep_timeout":
            self.play_voicemail(t)
        elif kind == "vm_done":
            self.agent_hangup(t, "voicemail_left")
        elif kind == "no_input":
            self.no_response(t, silence=True)
        elif kind == "transfer_start":
            self.do_transfer(t, self.transfer_target)
        elif kind == "transfer_timeout":
            self.transfer_failed(t)
        elif kind == "hangup":
            self.agent_hangup(t, self.pending_outcome)

    def advance(self, t, inclusive=False):
        guard = 0
        while (self.deadline is not None
               and (self.deadline < t or (inclusive and self.deadline <= t))
               and guard < 10000):
            self.fire()
            guard += 1

    # ----- events ------------------------------------------------------
    def handle(self, t, ev):
        typ = ev["type"]
        if typ == "connect":
            self.connected = True
            self.phase = "detect"
            self.enter("detect")
            self.set_timer(t + self.amd_timeout, "amd_timeout")
            return
        if typ == "end":
            self.ended = True
            if self.phase != "done":
                self.clear_timer()
                if self.connected:
                    self.finish(t, "incomplete", None)
                else:
                    self.finish(t, "no_answer", None)
            return
        phase = self.phase
        if phase == "done":
            return
        if typ == "hangup":
            if phase == "closing":
                self.finish(t, self.pending_outcome, "caller")
            else:
                self.finish(t, "abandoned", "caller")
            return
        if phase == "detect":
            if typ == "amd":
                if ev["result"] == "machine":
                    self.start_machine(t, beep_heard=False)
                else:
                    self.amd = ev["result"]
                    self.start_verify(t)
            elif typ == "user":
                # Filler or low-confidence speech does not count as speaking.
                if self.counts_as_speech(ev):
                    self.amd = "human"
                    self.start_verify(t)
            elif typ == "dtmf":
                # A key press is unambiguous PIN entry: keep the digit.
                self.amd = "human"
                self.start_verify(t)
                if ev["digit"].isdigit():
                    self.digits = ev["digit"]
                    if len(self.digits) >= len(self.pin):
                        self.check_pin(t, self.digits)
            elif typ == "beep":
                self.start_machine(t, beep_heard=True)
        elif phase == "vm":
            if typ == "beep":
                self.play_voicemail(t)
        elif phase in ("verify", "menu", "anything_else"):
            if typ in ("user", "dtmf"):
                self.on_input(t, ev)
        elif phase == "transfer_wait":
            if typ == "transfer":
                if ev["status"] == "answered":
                    self.transferred_to = self.transfer_target
                    self.finish(t, "transferred", None)
                else:
                    self.clear_timer()
                    self.transfer_failed(t)
        # vm_playing, notice, closing: other events are ignored.

    def feed(self, lines):
        if isinstance(lines, (str, bytes)):
            if isinstance(lines, bytes):
                lines = lines.decode("utf-8", "replace")
            lines = lines.splitlines()
        try:
            lines = list(lines)
        except Exception:
            lines = []
        for n, raw in enumerate(lines, 1):
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", "replace")
            if not isinstance(raw, str):
                self.errors.append((n, "bad_json"))
                continue
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            code = self.check(s)
            if isinstance(code, str):
                self.errors.append((n, code))
                continue
            t, ev = code
            self.last_t = t
            if ev["type"] == "end":
                self.ended = True
            self.advance(t, inclusive=ev["type"] == "end")
            if ev["type"] == "transfer" and self.phase != "transfer_wait":
                self.errors.append((n, "stray_transfer"))
                continue
            self.handle(t, ev)
        if self.phase != "done":
            # The log stopped without an `end` event.
            outcome = "incomplete" if self.connected else "no_answer"
            self.finish(self.last_t if self.last_t is not None else 0.0, outcome, None)
            if self.last_t is None:
                self.ended_at = None

    def check(self, s):
        """Validate one line. Return an error code or (t, event)."""
        try:
            ev = json.loads(s)
        except Exception:
            return "bad_json"
        if not isinstance(ev, dict):
            return "bad_json"
        t = ev.get("t")
        if not _num(t) or t < 0:
            return "bad_t"
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in EVENT_TYPES:
            return "bad_type"
        if not _validate_fields(ev):
            return "bad_field"
        if self.ended:
            return "after_end"
        t = _r(t)
        if self.last_t is not None and t < self.last_t:
            return "out_of_order"
        if typ == "connect":
            if self.connected:
                return "dup_connect"
        elif typ != "end" and not self.connected:
            return "before_connect"
        return t, ev

    def result(self):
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


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2,
             min_conf=0.6, prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0,
             pin="1234", leave_voicemail=True) -> dict:
    """Replay one call's event log and return what the agent did."""
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    call.feed(lines)
    return call.result()


def _fmt_t(t):
    return "%.3f" % t if _num(t) else "-"


def summary(result: dict) -> str:
    """Render a run_call result as the fixed-layout CALL SUMMARY text."""
    r = result if isinstance(result, dict) else {}
    outcome = r.get("outcome") or "-"
    if r.get("transferred_to"):
        outcome = "%s -> %s" % (outcome, r["transferred_to"])
    verified = "yes" if r.get("verified") else "no"
    interrupts = r.get("interrupts") if isinstance(r.get("interrupts"), (list, tuple)) else []
    errors = r.get("errors") if isinstance(r.get("errors"), (list, tuple)) else []
    out = [
        "CALL SUMMARY",
        "outcome: %s" % outcome,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            r.get("amd") or "-", verified,
            r.get("retries") if isinstance(r.get("retries"), int) else 0,
            len(interrupts), len(errors)),
        "ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"),
        "%6s  %-8s  %s" % ("t", "action", "detail"),
    ]
    for a in r.get("actions") or []:
        if not isinstance(a, dict):
            continue
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        t = a.get("t")
        t = "%6.3f" % t if _num(t) else "%6s" % "-"
        out.append(("%s  %-8s  %s" % (t, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for e in errors:
            line_no, code = (e[0], e[1]) if isinstance(e, (list, tuple)) and len(e) >= 2 else ("?", e)
            out.append("  line %s: %s" % (line_no, code))
    else:
        out.append("errors: none")
    return "\n".join(out)
