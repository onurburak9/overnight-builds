"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` simulates what the agent does and how the call ends;
``summary(result)`` renders the result as a short text report.

Time model
----------
Events are processed in log order.  Between events the agent's own timers fire:

* wait timers (AMD, beep, no-input, transfer) fire only when their deadline is
  strictly before the next event's time, so an event exactly at the deadline
  still counts ("up to" is inclusive);
* prompt-end timers (start the transfer after ``transfer_notice``, hang up
  after ``goodbye`` / ``transfer_failed`` / ``voicemail``) fire when their
  deadline is at or before the next event's time.

A log without an ``end`` event is treated as ending at its last valid event.
"""

import json
import math
import re

AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
DTMF_DIGITS = "0123456789*#"

# Prompts the caller may talk over (barge-in) and that are followed by listening.
LISTEN_PROMPTS = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")

FILLER = {
    "uh", "uhh", "um", "umm", "uhm", "er", "erm", "ah", "ahh", "eh", "oh",
    "hm", "hmm", "mm", "mmm", "mhm", "huh", "ok", "okay", "k",
}

NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}

MENU_WORDS = {
    "billing": ["billing", "bill", "bills", "payment", "payments", "pay",
                "invoice", "invoices", "balance", "charge", "charges"],
    "cancel": ["cancel", "cancellation", "cancelling", "canceling", "unsubscribe"],
    "hours": ["hours", "hour", "open", "opening", "opens", "closing", "closes"],
    "agent": ["agent", "representative", "rep", "operator", "person", "human",
              "someone", "somebody", "front desk"],
}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

YES_WORDS = ["yes", "yeah", "yep", "yup", "sure", "please"]
NO_WORDS = ["no", "nope", "nah", "nothing", "bye", "goodbye", "that's all",
            "that's it", "thats all", "thats it", "all set", "done"]


def _tokens(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _first_pos(tokens, phrases):
    """Earliest token index where any phrase (one or more words) starts, or None."""
    best = None
    for phrase in phrases:
        words = phrase.split()
        n = len(words)
        for i in range(len(tokens) - n + 1):
            if tokens[i:i + n] == words:
                if best is None or i < best:
                    best = i
                break
    return best


def _pick(tokens, table):
    """Key of ``table`` whose phrase appears earliest in ``tokens``."""
    best_key, best_pos = None, None
    for key, phrases in table.items():
        pos = _first_pos(tokens, phrases)
        if pos is not None and (best_pos is None or pos < best_pos):
            best_key, best_pos = key, pos
    return best_key


def _spoken_digits(text):
    out = []
    for tok in re.findall(r"\d|[a-z]+", text.lower()):
        if tok.isdigit():
            out.append(tok)
        elif tok in NUMBER_WORDS:
            out.append(NUMBER_WORDS[tok])
    return "".join(out)


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _num(x):
    return round(float(x), 6)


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

        self.connected = False
        self.finished = False
        self.end_seen = False
        self.last_t = None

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
        self.timer = None            # (deadline, kind, is_wait)
        self.prompt = None
        self.prompt_until = None
        self.accepting = False       # agent is taking caller input
        self.step_retries = 0
        self.wrong_pins = 0
        self.pin_buf = ""
        self.pending_outcome = None
        self.transfer_target = None
        self.fallback_tried = False

    # ----- bookkeeping ---------------------------------------------------
    def set_step(self, step):
        if self.step != step:
            self.step = step
            self.step_retries = 0
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def say(self, t, prompt):
        self.actions.append({"t": _num(t), "do": "say", "prompt": prompt})
        self.prompt = prompt
        length = self.vm_len if prompt == "voicemail" else self.prompt_len
        self.prompt_until = t + length
        self.accepting = prompt in LISTEN_PROMPTS
        self.timer = None

    def listen(self):
        self.timer = (self.prompt_until + self.no_input, "no_input", True)

    def finish(self, t, outcome, by):
        self.finished = True
        self.outcome = outcome
        self.ended_at = _num(t)
        self.hung_up_by = by
        self.timer = None
        self.accepting = False

    # ----- timers --------------------------------------------------------
    def advance(self, t):
        while self.timer is not None and not self.finished:
            deadline, kind, is_wait = self.timer
            if deadline < t or (deadline == t and not is_wait):
                self.timer = None
                self.fire(kind, deadline)
            else:
                break

    def fire(self, kind, t):
        if kind == "amd":
            self.amd = "unknown"
            self.start_human(t)
        elif kind == "beep":
            self.play_voicemail(t)
        elif kind == "no_input":
            self.failure(t, silence=True)
        elif kind == "transfer_go":
            self.do_transfer(t, self.transfer_target)
        elif kind == "transfer_wait":
            self.transfer_failed(t)
        elif kind == "hangup":
            self.actions.append({"t": _num(t), "do": "hangup"})
            self.finish(t, self.pending_outcome, "agent")

    # ----- flow ----------------------------------------------------------
    def start_human(self, t):
        self.set_step("verify")
        self.pin_buf = ""
        self.say(t, "greet_verify")
        self.listen()

    def start_machine(self, t):
        self.set_step("vm")
        self.accepting = False
        if not self.leave_voicemail:
            self.actions.append({"t": _num(t), "do": "hangup"})
            self.finish(t, "voicemail_skipped", "agent")
        else:
            self.timer = (t + self.beep_timeout, "beep", True)

    def play_voicemail(self, t):
        self.end_with(t, "voicemail", "voicemail_left")

    def end_with(self, t, prompt, outcome):
        self.pending_outcome = outcome
        self.say(t, prompt)
        self.accepting = False
        self.timer = (self.prompt_until, "hangup", False)

    def handoff(self, t, queue):
        self.set_step("transfer")
        self.transfer_target = queue
        self.say(t, "transfer_notice")
        self.timer = (self.prompt_until, "transfer_go", False)

    def do_transfer(self, t, queue):
        self.transfer_target = queue
        self.accepting = False
        self.actions.append({"t": _num(t), "do": "transfer", "to": queue})
        self.timer = (t + self.transfer_timeout, "transfer_wait", True)

    def transfer_failed(self, t):
        if self.transfer_target != "front_desk" and not self.fallback_tried:
            self.fallback_tried = True
            self.do_transfer(t, "front_desk")
        else:
            self.end_with(t, "transfer_failed", "transfer_failed")

    def waiting_transfer(self):
        return self.timer is not None and self.timer[1] == "transfer_wait"

    def failure(self, t, silence=False):
        """Silence after a prompt, or input that matched nothing."""
        self.pin_buf = ""
        if self.step == "anything_else":
            if silence:
                self.end_with(t, "goodbye", "completed")
                return
            if self.step_retries >= self.max_retries:
                self.handoff(t, "front_desk")
                return
            n = self.step_retries
            self.set_step("menu")
            self.step_retries = n + 1
            self.retries += 1
            self.say(t, "retry_menu")
            self.listen()
            return
        if self.step_retries >= self.max_retries:
            self.handoff(t, "front_desk")
            return
        self.step_retries += 1
        self.retries += 1
        self.say(t, "retry_verify" if self.step == "verify" else "retry_menu")
        self.listen()

    def pin_attempt(self, t, digits):
        self.pin_buf = ""
        if digits == self.pin:
            self.verified = True
            self.set_step("menu")
            self.say(t, "menu")
            self.listen()
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.end_with(t, "goodbye", "verify_failed")
        else:
            self.say(t, "retry_verify")
            self.listen()

    def route(self, t, choice):
        self.step_retries = 0
        if choice == "hours":
            self.set_step("anything_else")
            self.step_retries = 0
            self.say(t, "hours")
            self.listen()
        else:
            self.handoff(t, QUEUES[choice])

    # ----- caller input --------------------------------------------------
    def barge(self, t):
        """Caller input that counts; record an interrupt if a prompt is playing."""
        if self.prompt_until is not None and t < self.prompt_until:
            self.interrupts.append({"t": _num(t), "prompt": self.prompt})
            self.prompt_until = t

    def on_user(self, t, text, conf):
        if self.step == "detect":
            # Noise (no words) or low-confidence speech is not the person
            # speaking first; keep waiting for the detector.
            if not _tokens(text) or conf < self.min_conf:
                return
            self.amd = "human"
            self.timer = None
            self.start_human(t)
            return
        if not self.accepting:
            return
        toks = _tokens(text)
        filler = all(tok in FILLER for tok in toks)   # also true for empty text
        low = conf < self.min_conf
        playing = self.prompt_until is not None and t < self.prompt_until
        if filler:
            return
        if low:
            if not playing:
                self.failure(t)
            return
        self.barge(t)
        if self.step == "verify":
            digits = _spoken_digits(text)
            if digits:
                self.pin_attempt(t, digits)
            else:
                self.failure(t)
        elif self.step == "menu":
            choice = _pick(toks, MENU_WORDS)
            if choice:
                self.route(t, choice)
            else:
                self.failure(t)
        elif self.step == "anything_else":
            choice = _pick(toks, MENU_WORDS)
            if choice:
                self.route(t, choice)
                return
            answer = _pick(toks, {"no": NO_WORDS, "yes": YES_WORDS})
            if answer == "no":
                self.end_with(t, "goodbye", "completed")
            elif answer == "yes":
                self.set_step("menu")
                self.say(t, "menu")
                self.listen()
            else:
                self.failure(t)

    def on_dtmf(self, t, digit):
        if self.step == "detect":
            self.amd = "human"
            self.timer = None
            self.start_human(t)
            return
        if not self.accepting:
            return
        self.barge(t)
        if self.step == "verify":
            if digit == "*":
                self.pin_buf = ""
                self.timer = (t + self.no_input, "no_input", True)
            elif digit == "#":
                if self.pin_buf:
                    self.pin_attempt(t, self.pin_buf)
                else:
                    self.failure(t)
            else:
                self.pin_buf += digit
                if len(self.pin_buf) >= len(self.pin):
                    self.pin_attempt(t, self.pin_buf)
                else:
                    self.timer = (t + self.no_input, "no_input", True)
        elif self.step in ("menu", "anything_else"):
            choice = MENU_KEYS.get(digit)
            if choice:
                self.route(t, choice)
            else:
                self.failure(t)

    # ----- one log line --------------------------------------------------
    def error(self, n, code):
        self.errors.append((n, code))

    def feed(self, n, raw):
        if not isinstance(raw, str):
            if isinstance(raw, (bytes, bytearray)):
                try:
                    raw = raw.decode("utf-8")
                except Exception:
                    self.error(n, "bad_json")
                    return
            else:
                self.error(n, "bad_json")
                return
        s = raw.strip()
        if not s or s.startswith("#"):
            return
        try:
            ev = json.loads(s)
        except Exception:
            self.error(n, "bad_json")
            return
        if not isinstance(ev, dict):
            self.error(n, "bad_json")
            return
        t = ev.get("t")
        if not _is_number(t) or t < 0:
            self.error(n, "bad_t")
            return
        t = float(t)
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in EVENT_TYPES:
            self.error(n, "bad_type")
            return
        fields = self.check_fields(typ, ev)
        if fields is None:
            self.error(n, "bad_field")
            return
        if self.end_seen:
            self.error(n, "after_end")
            return
        if self.last_t is not None and t < self.last_t:
            self.error(n, "out_of_order")
            return
        if not self.connected and typ not in ("connect", "end"):
            self.error(n, "before_connect")
            return
        if typ == "connect" and self.connected:
            self.error(n, "dup_connect")
            return
        self.last_t = t

        if typ == "end":
            self.close(t)
            self.end_seen = True
            return
        if typ == "connect":
            self.connected = True
            self.set_step("detect")
            self.timer = (t + self.amd_timeout, "amd", True)
            return
        if not self.finished:
            self.advance(t)
        if self.finished:
            # The call is over: only a transfer result still gets a code,
            # because no transfer can be pending any more.
            if typ == "transfer":
                self.error(n, "stray_transfer")
            return
        if typ == "transfer":
            if not self.waiting_transfer():
                self.error(n, "stray_transfer")
                return
            if fields == "answered":
                self.transferred_to = self.transfer_target
                self.finish(t, "transferred", None)
            else:
                self.timer = None
                self.transfer_failed(t)
        elif typ == "hangup":
            self.finish(t, self.pending_outcome or "abandoned", "caller")
        elif typ == "amd":
            if self.step == "detect":
                self.amd = fields
                self.timer = None
                if fields == "machine":
                    self.start_machine(t)
                else:
                    self.start_human(t)
        elif typ == "beep":
            if self.step == "vm" and self.timer is not None and self.timer[1] == "beep":
                self.timer = None
                self.play_voicemail(t)
        elif typ == "user":
            self.on_user(t, fields[0], fields[1])
        elif typ == "dtmf":
            self.on_dtmf(t, fields)

    @staticmethod
    def check_fields(typ, ev):
        """Return the event's payload, or None when a field is bad."""
        if typ == "amd":
            r = ev.get("result")
            return r if isinstance(r, str) and r in AMD_RESULTS else None
        if typ == "transfer":
            s = ev.get("status")
            return s if isinstance(s, str) and s in TRANSFER_STATUSES else None
        if typ == "dtmf":
            d = ev.get("digit")
            return d if isinstance(d, str) and len(d) == 1 and d in DTMF_DIGITS else None
        if typ == "user":
            text = ev.get("text")
            if not isinstance(text, str):
                return None
            conf = ev.get("conf", None)
            if conf is None:
                conf = 1.0
            elif not _is_number(conf) or conf < 0 or conf > 1:
                return None
            return (text, float(conf))
        return True

    def close(self, t):
        """End of the log at time ``t`` (``None`` if no valid event at all)."""
        if self.finished:
            return
        if t is not None and self.connected:
            self.advance(t)
            if self.finished:
                return
        self.outcome = "incomplete" if self.connected else "no_answer"
        self.ended_at = None if t is None else _num(t)
        self.finished = True
        self.timer = None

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


def _param(v, default):
    """A finite, non-negative number as float, else ``default``."""
    return float(v) if _is_number(v) and v >= 0 else default


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    """Replay one call's event log and return what the agent did and how it ended."""
    # Odd parameter values fall back to the defaults, so that a bad setting
    # never surfaces as an error against a valid log line.
    call = _Call(_param(amd_timeout, 3.0), _param(beep_timeout, 5.0), _param(no_input, 5.0),
                 int(_param(max_retries, 2)), _param(min_conf, 0.6), _param(prompt_len, 2.0),
                 _param(vm_len, 12.0), _param(transfer_timeout, 20.0),
                 "1234" if pin is None else str(pin), bool(leave_voicemail))
    if lines is None:
        lines = []
    elif isinstance(lines, str):
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except Exception:
        lines = []
    for n, raw in enumerate(lines, start=1):
        try:
            call.feed(n, raw)
        except Exception:  # never crash on a messy log
            call.error(n, "bad_field")
    if not call.end_seen:
        try:
            call.close(call.last_t)
        except Exception:
            call.outcome = call.outcome or ("incomplete" if call.connected else "no_answer")
    return call.result()


def _fmt_t(t):
    try:
        return "%.3f" % float(t)
    except (TypeError, ValueError):
        return "-"


def summary(result: dict) -> str:
    """Render a ``run_call`` result as the CALL SUMMARY text."""
    r = result or {}
    outcome = r.get("outcome") or "-"
    if outcome == "transferred" and r.get("transferred_to"):
        outcome = "%s -> %s" % (outcome, r.get("transferred_to"))
    errors = r.get("errors") or []
    lines = [
        "CALL SUMMARY",
        "outcome: %s" % outcome,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            r.get("amd") or "-",
            "yes" if r.get("verified") else "no",
            r.get("retries") or 0,
            len(r.get("interrupts") or []),
            len(errors),
        ),
        "ended: %s  by: %s" % (
            "-" if r.get("ended_at") is None else _fmt_t(r.get("ended_at")),
            r.get("hung_up_by") or "-",
        ),
        "%6s  %-8s  %s" % ("t", "action", "detail"),
    ]
    for a in r.get("actions") or []:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        lines.append(("%6s  %-8s  %s" % (_fmt_t(a.get("t")), do, detail)).rstrip())
    if errors:
        lines.append("errors:")
        for item in errors:
            try:
                n, code = item
            except (TypeError, ValueError):
                continue
            lines.append("  line %s: %s" % (n, code))
    return "\n".join(lines)
