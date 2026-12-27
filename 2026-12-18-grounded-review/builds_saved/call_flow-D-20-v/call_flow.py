"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` walks the log on a timeline and returns what the agent did and how
the call ended; ``summary(result)`` renders that as a text report.

Timeline rules (decisions where the brief is silent):

* Prompts, closing prompts and the voicemail end exactly at ``start + length``; anything that
  happens at that instant happens after the prompt has finished.
* Timeouts (``amd_timeout``, ``beep_timeout``, ``no_input``, ``transfer_timeout``) are "up to":
  an event at exactly the deadline is still in time.  The ``end`` event, however, reaches every
  deadline at or before its own time.
* Nothing is run past the last event of the log: if the agent's hangup (or the transfer, etc.)
  would fall after the log ends, the call is ``incomplete``.
"""

import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_KEYS = "0123456789*#"

INPUT_PROMPTS = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")
MAX_WRONG_PINS = 3

QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}

FILLERS = {"uh", "uhh", "um", "umm", "uhm", "er", "erm", "ah", "oh", "hmm", "hm", "mm", "mhm",
           "huh", "ok", "okay"}
NUMBER_WORDS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3",
                "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
INTENT_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "invoice", "invoices",
                "charge", "charges", "1", "one"},
    "cancel": {"cancel", "cancellation", "canceling", "cancelling", "canceled", "cancelled",
               "2", "two"},
    "hours": {"hours", "hour", "open", "opening", "close", "closing", "3", "three"},
    "agent": {"agent", "representative", "rep", "operator", "person", "human", "someone",
              "0", "zero"},
}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please", "correct", "absolutely"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done", "not"}
NO_PHRASES = ("thats all", "thats it", "all set", "im good", "im fine")


def _tokens(text):
    text = text.lower().replace("'", "").replace("\u2019", "")
    return re.sub(r"[^a-z0-9]+", " ", text).split()


def _is_filler(text):
    return all(tok in FILLERS for tok in _tokens(text))  # empty speech counts as filler


def _spoken_digits(text):
    out = []
    for tok in _tokens(text):
        if tok.isdigit():
            out.append(tok)
        elif tok in NUMBER_WORDS:
            out.append(NUMBER_WORDS[tok])
    return "".join(out)


def _intent(text):
    toks = set(_tokens(text))
    found = [name for name, words in INTENT_WORDS.items() if toks & words]
    return found[0] if len(found) == 1 else None


def _yes_no(text):
    toks = _tokens(text)
    joined = " ".join(toks)
    yes = bool(set(toks) & YES_WORDS)
    no = bool(set(toks) & NO_WORDS) or any(p in joined for p in NO_PHRASES)
    if yes and not no:
        return "yes"
    if no and not yes:
        return "no"
    return None


def _num(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # an int too large for a float
        return False


def _r(x):
    return round(float(x), 9)


def _check_fields(ev):
    kind = ev["type"]
    if kind == "amd":
        return ev.get("result") in AMD_RESULTS
    if kind == "user":
        if not isinstance(ev.get("text"), str):
            return False
        if "conf" in ev:
            c = ev["conf"]
            return _num(c) and 0.0 <= c <= 1.0
        return True
    if kind == "dtmf":
        d = ev.get("digit")
        return isinstance(d, str) and len(d) == 1 and d in DTMF_KEYS
    if kind == "transfer":
        return ev.get("status") in TRANSFER_STATUSES
    return True


class _Call:
    def __init__(self, amd_timeout, beep_timeout, no_input, max_retries, min_conf, prompt_len,
                 vm_len, transfer_timeout, pin, leave_voicemail):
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
        self.playing = None          # id of the prompt being played, or None
        self.timer = None            # (deadline, kind, fires_at_deadline)
        self.closing = None          # outcome decided while a closing prompt plays
        self.beep_wait = False
        self.step_retries = 0
        self.wrong_pins = 0
        self.keys = ""
        self.target = None
        self.awaiting_transfer = False
        self.fallback_used = False

    # ---- bookkeeping -------------------------------------------------------------------
    def enter(self, step):
        self.step = step
        self.step_retries = 0
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def say(self, prompt, t, length=None):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.playing = prompt
        self.timer = (_r(t + (self.prompt_len if length is None else length)), "prompt_end", True)

    def finish(self, outcome, t, by):
        self.done = True
        self.outcome = outcome
        self.ended_at = None if t is None else _r(t)
        self.hung_up_by = by
        self.timer = None
        self.playing = None

    def agent_hangup(self, outcome, t):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(outcome, t, "agent")

    def wait_input(self, t):
        self.timer = (_r(t + self.no_input), "no_input", False)

    # ---- timers ------------------------------------------------------------------------
    def run_timers(self, t, is_end=False):
        while not self.done and self.timer is not None:
            deadline, kind, inclusive = self.timer
            if not (deadline < t or ((inclusive or is_end) and deadline <= t)):
                break
            self.timer = None
            self.fire(kind, deadline)

    def fire(self, kind, t):
        if kind == "amd":
            self.human("unknown", t)
        elif kind == "beep":
            self.start_voicemail(t)
        elif kind == "prompt_end":
            prompt, self.playing = self.playing, None
            if prompt in INPUT_PROMPTS:
                self.wait_input(t)
            elif prompt == "transfer_notice":
                self.do_transfer(self.target, t)
            elif prompt == "voicemail":
                self.agent_hangup("voicemail_left", t)
            else:  # goodbye, transfer_failed
                self.agent_hangup(self.closing, t)
        elif kind == "no_input":
            if self.step == "verify" and self.keys:
                self.check_pin(self.keys, t)
            else:
                self.no_match(t)
        elif kind == "transfer":
            self.transfer_result("no_answer", t)

    # ---- flow --------------------------------------------------------------------------
    def connect(self, t):
        self.connected = True
        self.enter("detect")
        self.timer = (_r(t + self.amd_timeout), "amd", False)

    def human(self, amd, t):
        self.amd = amd
        self.enter("verify")
        self.say("greet_verify", t)

    def machine(self, t):
        self.amd = "machine"
        self.enter("vm")
        if not self.leave_voicemail:
            self.agent_hangup("voicemail_skipped", t)
            return
        self.beep_wait = True
        self.timer = (_r(t + self.beep_timeout), "beep", False)

    def start_voicemail(self, t):
        self.beep_wait = False
        self.say("voicemail", t, self.vm_len)

    def close(self, prompt, outcome, t):
        self.closing = outcome
        self.say(prompt, t)

    def no_match(self, t):
        if self.step_retries < self.max_retries:
            self.step_retries += 1
            self.retries += 1
            self.say("retry_verify" if self.step == "verify" else "retry_menu", t)
        else:
            self.start_transfer("front_desk", t)

    def check_pin(self, code, t):
        self.keys = ""
        if code == self.pin:
            self.verified = True
            self.enter("menu")
            self.say("menu", t)
            return
        self.wrong_pins += 1
        if self.wrong_pins >= MAX_WRONG_PINS:
            self.close("goodbye", "verify_failed", t)
        else:
            self.say("retry_verify", t)

    def choose(self, intent, t):
        if intent == "hours":
            self.enter("anything_else")
            self.say("hours", t)
        else:
            self.start_transfer(QUEUES[intent], t)

    def start_transfer(self, target, t):
        self.enter("transfer")
        self.target = target
        self.say("transfer_notice", t)

    def do_transfer(self, target, t):
        self.target = target
        self.actions.append({"t": _r(t), "do": "transfer", "to": target})
        self.awaiting_transfer = True
        self.timer = (_r(t + self.transfer_timeout), "transfer", False)

    def transfer_result(self, status, t):
        self.awaiting_transfer = False
        self.timer = None
        if status == "answered":
            self.transferred_to = self.target
            self.finish("transferred", t, None)
        elif self.target != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.do_transfer("front_desk", t)
        else:
            self.close("transfer_failed", "transfer_failed", t)

    # ---- caller input ------------------------------------------------------------------
    def caller_input(self, ev, t):
        if self.step not in ("verify", "menu", "anything_else"):
            return
        is_key = ev["type"] == "dtmf"
        if not is_key and _is_filler(ev["text"]):
            return
        low = (not is_key) and _num(ev.get("conf")) and ev["conf"] < self.min_conf
        if self.playing is not None:
            if self.playing not in INPUT_PROMPTS or low:
                return
            self.interrupts.append({"t": _r(t), "prompt": self.playing})
            self.playing = None
            self.timer = None
        if self.step == "verify":
            self.verify_input(ev, low, t)
        elif low:
            self.no_match(t)
        else:
            intent = MENU_KEYS.get(ev["digit"]) if is_key else _intent(ev["text"])
            if intent:
                self.choose(intent, t)
            elif self.step == "anything_else" and not is_key and _yes_no(ev["text"]) == "yes":
                self.enter("menu")
                self.say("menu", t)
            elif self.step == "anything_else" and not is_key and _yes_no(ev["text"]) == "no":
                self.close("goodbye", "completed", t)
            else:
                self.no_match(t)

    def verify_input(self, ev, low, t):
        if ev["type"] == "dtmf":
            d = ev["digit"]
            if d.isdigit():
                self.keys += d
                if len(self.keys) >= len(self.pin):
                    self.check_pin(self.keys, t)
                else:
                    self.wait_input(t)
            elif d == "#" and self.keys:
                self.check_pin(self.keys, t)
            elif d == "*" and self.keys:
                self.keys = ""
                self.wait_input(t)
            else:
                self.no_match(t)
            return
        self.keys = ""
        digits = "" if low else _spoken_digits(ev["text"])
        if digits:
            self.check_pin(digits, t)
        else:
            self.no_match(t)

    # ---- one valid event ---------------------------------------------------------------
    def event(self, ev, t):
        kind = ev["type"]
        self.run_timers(t)
        if self.done:
            return
        if kind == "hangup":
            if self.closing is not None:
                self.finish(self.closing, t, "caller")
            else:
                self.finish("abandoned", t, "caller")
        elif kind == "amd":
            if self.step == "detect":
                if ev["result"] == "machine":
                    self.machine(t)
                else:
                    self.human(ev["result"], t)
        elif kind == "beep":
            if self.beep_wait:
                self.timer = None
                self.start_voicemail(t)
        elif kind in ("user", "dtmf"):
            if self.step == "detect":
                self.human("human", t)
            else:
                self.caller_input(ev, t)
        elif kind == "transfer":
            self.transfer_result(ev["status"], t)

    def result(self, errors):
        return {
            "outcome": self.outcome,
            "ended_at": self.ended_at,
            "hung_up_by": self.hung_up_by,
            "amd": self.amd,
            "verified": self.verified,
            "transferred_to": self.transferred_to,
            "steps": self.steps,
            "actions": self.actions,
            "interrupts": self.interrupts,
            "retries": self.retries,
            "errors": errors,
        }


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf, prompt_len, vm_len,
                 transfer_timeout, pin, leave_voicemail)
    errors = []
    if isinstance(lines, bytes):
        lines = lines.decode("utf-8", "replace")
    if isinstance(lines, str):
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except TypeError:
        lines = []

    log_ended = False
    last_t = None
    for n, raw in enumerate(lines, 1):
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        if isinstance(raw, str):
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
        else:
            s = None
        if log_ended:
            errors.append((n, "after_end"))
            continue
        try:
            ev = json.loads(s) if s is not None else None
        except (ValueError, RecursionError):  # RecursionError: deeply nested JSON
            ev = None
        if not isinstance(ev, dict):
            errors.append((n, "bad_json"))
            continue
        t = ev.get("t")
        if not _num(t) or t < 0:
            errors.append((n, "bad_t"))
            continue
        kind = ev.get("type")
        if kind not in EVENT_TYPES:
            errors.append((n, "bad_type"))
            continue
        if not _check_fields(ev):
            errors.append((n, "bad_field"))
            continue
        t = float(t)
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        last_t = t

        if kind == "end":
            log_ended = True
            call.run_timers(t, is_end=True)
            if not call.done:
                call.finish("incomplete" if call.connected else "no_answer", t, None)
            continue
        if kind == "connect":
            if call.connected:
                errors.append((n, "dup_connect"))
            else:
                call.connect(t)
            continue
        if not call.connected:
            errors.append((n, "before_connect"))
            continue
        if kind == "transfer":
            call.run_timers(t)
            if not call.awaiting_transfer:
                errors.append((n, "stray_transfer"))
                continue
        call.event(ev, t)

    if not call.done:  # no end event: the log was cut short
        call.finish("incomplete" if call.connected else "no_answer", last_t, None)
    return call.result(errors)


def _fmt_t(x):
    return "%.3f" % x if _num(x) else "-"


def summary(result: dict) -> str:
    r = result if isinstance(result, dict) else {}
    outcome = r.get("outcome") or "-"
    line = "outcome: %s" % outcome
    if r.get("transferred_to"):
        line += " -> %s" % r["transferred_to"]
    out = ["CALL SUMMARY", line]
    out.append("amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
        r.get("amd") or "-", "yes" if r.get("verified") else "no", r.get("retries", 0) or 0,
        len(r.get("interrupts") or []), len(r.get("errors") or [])))
    out.append("ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"))
    out.append("     t  action    detail")
    for a in r.get("actions") or []:
        do = a.get("do", "")
        detail = a.get("prompt") if do == "say" else a.get("to") if do == "transfer" else ""
        t = a.get("t")
        tt = "%6.3f" % t if _num(t) else "%6s" % "-"
        out.append(("%s  %-8s  %s" % (tt, do, detail or "")).rstrip())
    out.append("errors:")
    for e in r.get("errors") or []:
        out.append("  line %s: %s" % (e[0], e[1]))
    return "\n".join(out)
