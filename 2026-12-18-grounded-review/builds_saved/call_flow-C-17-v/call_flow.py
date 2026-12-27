"""Replay one outbound voice-agent call from its JSON Lines event log.

`run_call(lines, ...)` returns what the agent did and how the call ended;
`summary(result)` renders that result as a fixed-layout text report.
Standard library only.
"""

import json
import math
import re

EVENT_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}
DTMF_DIGITS = set("0123456789*#")

FILLERS = {
    "uh", "uhh", "uhm", "um", "umm", "er", "erm", "ah", "eh", "hm", "hmm", "mm",
    "mhm", "ok", "okay", "k", "huh",
}
DIGIT_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
MENU_KEYWORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "pay", "invoice", "charge", "charges"},
    "cancel": {"cancel", "cancellation", "cancelling", "canceling", "cancelled", "canceled"},
    "hours": {"hours", "hour", "open", "opening", "close", "closing"},
    "agent": {"agent", "representative", "operator", "person", "human", "someone", "somebody"},
}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye"}
NO_PHRASES = ("that's all", "thats all", "that is all", "that's it", "thats it", "all set", "i'm good", "im good")
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
INPUT_PROMPTS = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}
MAX_WRONG_PINS = 3

# timer kinds
_WAIT = "wait"    # waits for an event; an event at the deadline itself still counts
_AGENT = "agent"  # something the agent does at a fixed time


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(float(x))
    except OverflowError:  # a JSON integer too large for a float
        return False


def _r(x):
    return round(float(x), 6)


def _words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


class _Call:
    def __init__(self, p):
        self.p = p
        self.outcome = None          # final outcome once decided
        self.done = False            # call over
        self.ended_at = None
        self.hung_up_by = None
        self.amd = None
        self.verified = False
        self.transferred_to = None
        self.steps = []
        self.actions = []
        self.interrupts = []
        self.retries = 0
        self.connected = False
        self.step = None
        self.timer = None            # (deadline, mode, kind)
        self.prompt = None           # (id, start, end) of the prompt playing
        self.step_retries = 0
        self.wrong_pins = 0
        self.dtmf_buf = ""
        self.transfer_target = None  # queue of a transfer waiting for its status
        self.transfer_fallback_used = False
        self.pending_queue = None    # queue to transfer to after the notice
        self.beep_heard = False      # a beep arrived while still detecting
        self.vm_playing = False      # the voicemail message is being recorded

    # ---- helpers -------------------------------------------------------
    def enter(self, step):
        self.step = step
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def say(self, t, prompt, wait_input=True):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        end = _r(t + self.p["prompt_len"])
        self.prompt = (prompt, t, end)
        if wait_input:
            self.timer = (_r(end + self.p["no_input"]), _WAIT, "no_input")
        return end

    def hangup(self, t):
        t = _r(t)
        self.actions.append({"t": t, "do": "hangup"})
        self.finish(t, "agent")

    def finish(self, t, by):
        self.done = True
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.timer = None
        self.prompt = None
        self.transfer_target = None  # a status after the call is over is stray

    def decide_and_close(self, t, outcome, prompt):
        """Say a final prompt, then hang up when it ends."""
        self.outcome = outcome
        end = self.say(t, prompt, wait_input=False)
        self.timer = (end, _AGENT, "hangup")

    def playing(self, t):
        return self.prompt is not None and self.prompt[1] <= t < self.prompt[2]

    # ---- timers --------------------------------------------------------
    def fire_due(self, t, inclusive_wait):
        while self.timer is not None and not self.done:
            deadline, mode, kind = self.timer
            if mode == _AGENT or inclusive_wait:
                due = deadline <= t
            else:
                due = deadline < t
            if not due:
                return
            self.timer = None
            self.on_timer(deadline, kind)

    def on_timer(self, t, kind):
        if kind == "amd":
            self.amd = "unknown"
            self.greet(t)
        elif kind == "beep":
            self.leave_vm(t)
        elif kind == "hangup":
            if self.vm_playing:
                self.vm_playing = False
                self.outcome = "voicemail_left"  # only once the message has played in full
            self.hangup(t)
        elif kind == "transfer":
            self.do_transfer(t, self.pending_queue)
        elif kind == "transfer_timeout":
            self.transfer_result(t, "no_answer")
        elif kind == "no_input":
            self.prompt = None
            if self.step == "verify" and self.dtmf_buf:
                buf, self.dtmf_buf = self.dtmf_buf, ""
                self.check_pin(t, buf)
            elif self.step == "anything_else":
                self.decide_and_close(t, "completed", "goodbye")
            else:
                self.no_match(t)

    # ---- flow ----------------------------------------------------------
    def connect(self, t):
        self.connected = True
        self.enter("detect")
        self.timer = (_r(t + self.p["amd_timeout"]), _WAIT, "amd")

    def greet(self, t):
        self.enter("verify")
        self.step_retries = 0
        self.say(t, "greet_verify")

    def machine(self, t):
        self.amd = "machine"
        self.enter("vm")
        if not self.p["leave_voicemail"]:
            self.outcome = "voicemail_skipped"
            self.hangup(t)
        elif self.beep_heard:
            self.leave_vm(t)  # the beep came before the detector's verdict
        else:
            self.timer = (_r(t + self.p["beep_timeout"]), _WAIT, "beep")

    def leave_vm(self, t):
        self.vm_playing = True
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": "voicemail"})
        end = _r(t + self.p["vm_len"])
        self.prompt = ("voicemail", t, end)
        self.timer = (end, _AGENT, "hangup")

    def no_match(self, t):
        if self.step_retries >= self.p["max_retries"]:
            self.handoff(t, "front_desk")
            return
        self.step_retries += 1
        self.retries += 1
        if self.step == "verify":
            self.say(t, "retry_verify")
        else:
            self.enter("menu")
            self.say(t, "retry_menu")

    def handoff(self, t, queue):
        self.enter("transfer")
        self.pending_queue = queue
        end = self.say(t, "transfer_notice", wait_input=False)
        self.timer = (end, _AGENT, "transfer")

    def do_transfer(self, t, queue):
        t = _r(t)
        self.actions.append({"t": t, "do": "transfer", "to": queue})
        self.prompt = None
        self.transfer_target = queue
        self.timer = (_r(t + self.p["transfer_timeout"]), _WAIT, "transfer_timeout")

    def transfer_result(self, t, status):
        queue, self.transfer_target = self.transfer_target, None
        self.timer = None
        if status == "answered":
            self.outcome = "transferred"
            self.transferred_to = queue
            self.finish(t, None)
        elif queue != "front_desk" and not self.transfer_fallback_used:
            self.transfer_fallback_used = True
            self.do_transfer(t, "front_desk")
        else:
            self.decide_and_close(t, "transfer_failed", "transfer_failed")

    def check_pin(self, t, digits):
        if digits == str(self.p["pin"]):
            self.verified = True
            self.dtmf_buf = ""
            self.enter("menu")
            self.step_retries = 0
            self.say(t, "menu")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= MAX_WRONG_PINS:
            self.decide_and_close(t, "verify_failed", "goodbye")
        else:
            self.say(t, "retry_verify")

    def choose(self, t, intent):
        self.step_retries = 0
        if intent == "hours":
            self.enter("anything_else")
            self.say(t, "hours")
        else:
            self.handoff(t, QUEUES[intent])

    # ---- inputs --------------------------------------------------------
    def interrupt_if_playing(self, t):
        if self.playing(t):
            self.interrupts.append({"t": _r(t), "prompt": self.prompt[0]})
        self.prompt = None

    def on_user(self, t, text, conf):
        if self.step == "detect":
            if not _words(text):
                return  # an empty transcript is not the person speaking
            self.amd = "human"
            self.greet(t)
            return
        if self.step not in ("verify", "menu", "anything_else") or self.timer is None \
                or self.timer[2] != "no_input":
            return  # nothing is listening (notice, transfer, goodbye, voicemail)
        words = _words(text)
        if not words or all(w in FILLERS for w in words):
            return
        if conf < self.p["min_conf"]:
            if self.playing(t):
                return
            self.no_match(t)
            return
        self.interrupt_if_playing(t)
        if self.step == "verify":
            self.dtmf_buf = ""
            digits = "".join(DIGIT_WORDS.get(w) or "".join(c for c in w if c.isdigit())
                             for w in words)
            if digits:
                self.check_pin(t, digits)
            else:
                self.no_match(t)
            return
        intent = _menu_intent(text, words)
        if intent:
            self.choose(t, intent)
            return
        if self.step == "anything_else":
            low = " ".join(words)
            if any(w in NO_WORDS for w in words) or any(ph in low for ph in NO_PHRASES):
                self.decide_and_close(t, "completed", "goodbye")
                return
            if any(w in YES_WORDS for w in words):
                self.enter("menu")
                self.step_retries = 0
                self.say(t, "menu")
                return
        self.no_match(t)

    def on_dtmf(self, t, digit):
        if self.step == "detect":
            self.amd = "human"
            self.greet(t)
            return
        if self.step not in ("verify", "menu", "anything_else") or self.timer is None \
                or self.timer[2] != "no_input":
            return
        self.interrupt_if_playing(t)
        if self.step == "verify":
            if digit == "*":
                self.dtmf_buf = ""
                self.timer = (_r(t + self.p["no_input"]), _WAIT, "no_input")
                return
            if digit == "#":
                buf, self.dtmf_buf = self.dtmf_buf, ""
                if buf:
                    self.check_pin(t, buf)
                else:
                    self.no_match(t)
                return
            self.dtmf_buf += digit
            if len(self.dtmf_buf) >= len(str(self.p["pin"])):
                buf, self.dtmf_buf = self.dtmf_buf, ""
                self.check_pin(t, buf)
            else:
                self.timer = (_r(t + self.p["no_input"]), _WAIT, "no_input")
            return
        intent = MENU_KEYS.get(digit)
        if intent:
            self.choose(t, intent)
        else:
            self.no_match(t)


NEGATIONS = {"not", "no", "don't", "dont", "never", "without"}
ACCOUNT_WORDS = {"account", "accounts", "subscription", "plan", "service", "membership"}


def _word_intent(words, i):
    """Intent of words[i] in context, or None."""
    w = words[i]
    if i > 0 and words[i - 1] in NEGATIONS:
        return None  # "not billing"
    if w in ("open", "opening", "close", "closing"):
        near = words[i + 1:i + 4]
        if any(x in ACCOUNT_WORDS for x in near):
            # "close my account" is a cancellation; "open a new account" is not hours
            return "cancel" if w in ("close", "closing") else None
    for intent, kws in MENU_KEYWORDS.items():
        if w in kws:
            return intent
    return None


def _menu_intent(text, words):
    best = None
    for i in range(len(words)):
        intent = _word_intent(words, i)
        if intent:
            best = (i, intent)
            break
    low = " ".join(words)
    if "front desk" in low:
        pos = low.split("front desk")[0].count(" ")
        if best is None or pos < best[0]:
            best = (pos, "agent")
    if best:
        return best[1]
    digits = [w for w in words if w.isdigit()] + [DIGIT_WORDS[w] for w in words if w in DIGIT_WORDS]
    if len(words) <= 3 and len(digits) == 1 and digits[0] in MENU_KEYS:
        return MENU_KEYS[digits[0]]
    return None


def _validate(ev):
    """Return an error code for a decoded event, or None."""
    if not isinstance(ev, dict):
        return "bad_json"
    if "t" not in ev or not _num(ev["t"]) or ev["t"] < 0:
        return "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return "bad_type"
    if typ == "amd":
        r = ev.get("result")
        if not isinstance(r, str) or r not in AMD_RESULTS:
            return "bad_field"
    elif typ == "user":
        if not isinstance(ev.get("text"), str):
            return "bad_field"
        if "conf" in ev and ev["conf"] is not None:
            c = ev["conf"]
            if not _num(c) or c < 0 or c > 1:
                return "bad_field"
    elif typ == "dtmf":
        d = ev.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return "bad_field"
    elif typ == "transfer":
        st = ev.get("status")
        if not isinstance(st, str) or st not in TRANSFER_STATUSES:
            return "bad_field"
    return None


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    p = dict(amd_timeout=amd_timeout, beep_timeout=beep_timeout, no_input=no_input,
             max_retries=max_retries, min_conf=min_conf, prompt_len=prompt_len, vm_len=vm_len,
             transfer_timeout=transfer_timeout, pin=pin, leave_voicemail=leave_voicemail)
    call = _Call(p)
    errors = []

    if lines is None:
        lines = []
    elif isinstance(lines, (bytes, bytearray)):
        lines = bytes(lines).decode("utf-8", "replace").splitlines()
    elif isinstance(lines, str):
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except TypeError:
        lines = []

    last_t = None
    end_t = None
    seen_end = False

    for n, raw in enumerate(lines, start=1):
        if isinstance(raw, (bytes, bytearray)):
            raw = bytes(raw).decode("utf-8", "replace")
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
        code = _validate(ev)
        if code:
            errors.append((n, code))
            continue
        t, typ = float(ev["t"]), ev["type"]
        if seen_end:
            errors.append((n, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        if not call.connected and typ not in ("connect", "end"):
            errors.append((n, "before_connect"))
            continue
        if typ == "connect" and call.connected:
            errors.append((n, "dup_connect"))
            continue
        if typ == "transfer" and call.transfer_target is None:
            # a status may arrive at the very moment the agent starts the transfer
            tm = call.timer
            if tm is not None and tm[2] == "transfer" and tm[0] <= t and not call.done:
                call.fire_due(t, inclusive_wait=False)
            if call.transfer_target is None:
                errors.append((n, "stray_transfer"))
                continue
        last_t = t

        if typ == "end":
            seen_end = True
            end_t = t
            if call.connected:
                call.fire_due(t, inclusive_wait=True)
            continue

        call.fire_due(t, inclusive_wait=False)
        if typ == "connect":
            call.connect(t)
            continue
        if call.done:
            continue  # call already over; later events change nothing
        if typ == "hangup":
            if call.outcome is None:
                call.outcome = "abandoned"
            call.finish(t, "caller")
        elif typ == "amd":
            if call.step == "detect":
                call.timer = None
                call.amd = ev["result"]
                if ev["result"] == "machine":
                    call.machine(t)
                else:
                    call.greet(t)
        elif typ == "beep":
            if call.step == "vm" and call.timer is not None and call.timer[2] == "beep":
                call.timer = None
                call.leave_vm(t)
            elif call.step == "detect":
                call.beep_heard = True
        elif typ == "user":
            conf = ev.get("conf")
            call.on_user(t, ev["text"], 1.0 if conf is None else float(conf))
        elif typ == "dtmf":
            call.on_dtmf(t, ev["digit"])
        elif typ == "transfer":
            call.transfer_result(t, ev["status"])

    if not call.connected:
        outcome = "no_answer"
        ended_at = end_t if end_t is not None else last_t
        hung_up_by = None
    else:
        # The log is the record of the call: anything still playing or pending when it
        # stops (a goodbye, a voicemail, a transfer) did not finish inside it.
        if call.done:
            outcome = call.outcome
            ended_at = call.ended_at
            hung_up_by = call.hung_up_by
        else:
            outcome = "incomplete"
            ended_at = end_t if end_t is not None else last_t
            hung_up_by = None

    return {
        "outcome": outcome,
        "ended_at": None if ended_at is None else _r(ended_at),
        "hung_up_by": hung_up_by,
        "amd": call.amd,
        "verified": call.verified,
        "transferred_to": call.transferred_to,
        "steps": list(call.steps),
        "actions": call.actions,
        "interrupts": call.interrupts,
        "retries": call.retries,
        "errors": errors,
    }


def _fmt_t(t):
    return "-" if t is None else "%.3f" % t


def summary(result: dict) -> str:
    r = result or {}
    outcome = r.get("outcome") or "-"
    if r.get("transferred_to"):
        outcome += " -> %s" % r["transferred_to"]
    out = ["CALL SUMMARY", "outcome: %s" % outcome]
    out.append("amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
        r.get("amd") or "-",
        "yes" if r.get("verified") else "no",
        r.get("retries", 0),
        len(r.get("interrupts") or []),
        len(r.get("errors") or []),
    ))
    out.append("ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"))
    acts = r.get("actions") or []
    # times are right-aligned in a 6-wide column, widened only if a time needs more
    w = max([6] + [len("%.3f" % a.get("t", 0.0)) for a in acts])
    out.append("%*s  %-8s  %s" % (w, "t", "action", "detail"))
    for a in acts:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%*.3f  %-8s  %s" % (w, a.get("t", 0.0), do, detail)).rstrip())
    errs = r.get("errors") or []
    if errs:
        out.append("errors:")
        for ln, code in errs:
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
