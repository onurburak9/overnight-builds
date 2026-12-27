"""Replay one outbound voice-agent call from its JSON Lines event log.

Standard library only.  ``run_call`` replays the log and returns what the
agent did and how the call ended; ``summary`` renders that result as text.

Decisions taken where the brief is silent are noted inline (search "Decision").
"""

import copy
import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

INTERRUPTIBLE = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")
FILLERS = {"uh", "um", "uhm", "er", "ok", "okay", "hmm", "mm", "mhm", "uh huh"}
FILLER_WORDS = {"uh", "um", "uhm", "er", "ok", "okay", "hmm", "mm", "mhm"}
NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
MENU_WORDS = {
    "billing": {"billing", "bill", "bills", "invoice", "payment", "payments"},
    "cancel": {"cancel", "cancellation", "canceling", "cancelling", "cancelled", "canceled"},
    "hours": {"hours", "hour", "open", "opening"},
    "agent": {"agent", "representative", "rep", "operator", "person", "human", "someone"},
}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "sure", "yup"}
NO_WORDS = {"no", "nope", "nothing", "bye", "goodbye", "done"}
THANKS_WORDS = {"thanks", "thank"}
MAX_PIN_FAILURES = 3


def _round(x):
    return round(float(x), 6)


def _words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _is_filler(text):
    """True for an utterance made only of backchannel words ("uh", "ok ok", "um, okay")."""
    norm = " ".join(_words(text))
    if norm == "" or norm in FILLERS:
        return True
    words = re.sub(r"\buh huh\b", "uh", norm).split()
    return all(w in FILLER_WORDS for w in words)


def _is_number(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(float(v))
    except (OverflowError, ValueError):
        return False  # an int too large for a float


def _validate(ev):
    """Return an error code, or None if the event is well formed."""
    t = ev.get("t")
    if not _is_number(t) or t < 0:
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
            if not _is_number(c) or c < 0 or c > 1:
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

        self.phase = "pre"   # pre detect vm_wait vm_play verify menu anything_else
        #                      transfer_notice transfer_wait closing done
        self.timer = None    # (deadline, kind)
        self.prompt = None   # (prompt_id, ends_at) of the prompt playing
        self.outcome = None
        self.pending_outcome = None
        self.ended_at = None
        self.hung_up_by = None
        self.amd = None
        self.verified = False
        self.transferred_to = None
        self.steps = []
        self.actions = []
        self.interrupts = []
        self.retries = 0
        self.step_retries = 0
        self.pin_failures = 0
        self.dtmf_buf = ""
        self.queue = None
        self.fallback_used = False
        self.beep_seen = False

    # ----- helpers -------------------------------------------------------
    def set_step(self, step):
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)
            self.step_retries = 0

    def say(self, t, prompt):
        t = _round(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = (prompt, _round(t + self.prompt_len))

    def listen(self, t, prompt):
        """Say an interruptible prompt and wait for input after it."""
        self.say(t, prompt)
        self.timer = (_round(t + self.prompt_len + self.no_input), "no_input")

    def finish(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = _round(t)
        self.hung_up_by = by
        self.phase = "done"
        self.timer = None
        self.prompt = None

    def agent_hangup(self, t):
        self.actions.append({"t": _round(t), "do": "hangup"})
        self.finish(t, self.pending_outcome, "agent")

    def close(self, t, prompt, outcome):
        """Say a farewell prompt, then hang up when it ends."""
        self.say(t, prompt)
        self.phase = "closing"
        self.pending_outcome = outcome
        self.timer = (_round(t + self.prompt_len), "hangup")

    def playing(self, t):
        return self.prompt is not None and t < self.prompt[1]

    # ----- flow ----------------------------------------------------------
    def greet(self, t):
        self.set_step("verify")
        self.phase = "verify"
        self.listen(t, "greet_verify")

    def start_voicemail(self, t):
        self.set_step("vm")
        self.say(t, "voicemail")
        self.prompt = None  # not interruptible; nothing listens to it
        self.phase = "vm_play"
        self.pending_outcome = "voicemail_left"
        self.timer = (_round(t + self.vm_len), "hangup")

    def go_menu(self, t, prompt="menu"):
        self.set_step("menu")
        self.phase = "menu"
        self.listen(t, prompt)

    def start_transfer(self, t, queue):
        self.set_step("transfer")
        self.say(t, "transfer_notice")
        self.phase = "transfer_notice"
        self.queue = queue
        self.timer = (_round(t + self.prompt_len), "notice_done")

    def do_transfer(self, t, queue):
        self.queue = queue
        self.actions.append({"t": _round(t), "do": "transfer", "to": queue})
        self.phase = "transfer_wait"
        self.prompt = None
        self.timer = (_round(t + self.transfer_timeout), "transfer_timeout")

    def transfer_result(self, t, status):
        if status == "answered":
            self.transferred_to = self.queue
            self.finish(t, "transferred", None)
            return
        # Decision: fall back to front_desk once, only if it was not the
        # queue that just failed.
        if self.queue != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.do_transfer(t, "front_desk")
            return
        self.close(t, "transfer_failed", "transfer_failed")

    def no_match(self, t):
        """Silence or unrecognised input: re-prompt or hand off."""
        if self.phase == "verify":
            retry_prompt = "retry_verify"
        else:
            self.set_step("menu")
            self.phase = "menu"
            retry_prompt = "retry_menu"
        if self.step_retries < self.max_retries:
            self.step_retries += 1
            self.retries += 1
            self.listen(t, retry_prompt)
        else:
            self.start_transfer(t, "front_desk")

    def check_pin(self, t, digits):
        self.dtmf_buf = ""
        if digits == self.pin:
            self.verified = True
            self.go_menu(t)
            return
        self.pin_failures += 1
        if self.pin_failures >= MAX_PIN_FAILURES:
            self.close(t, "goodbye", "verify_failed")
        else:
            self.listen(t, "retry_verify")

    def choose(self, t, intent):
        if intent == "hours":
            self.set_step("anything_else")
            self.phase = "anything_else"
            self.listen(t, "hours")
        else:
            self.start_transfer(t, QUEUES[intent])

    # ----- timers --------------------------------------------------------
    def run_timers(self, upto, inclusive):
        while self.timer is not None:
            deadline, kind = self.timer
            if deadline < upto or (inclusive and deadline <= upto):
                self.timer = None
                self.fire(deadline, kind)
            else:
                break

    def advance_for_transfer(self, t):
        """Run timers before a transfer result at t.  A transfer placed at
        exactly t (notice ends at t) is placed first, so the result can be
        for it."""
        self.run_timers(t, False)
        if self.timer is not None and self.timer[1] == "notice_done" and self.timer[0] <= t:
            deadline, kind = self.timer
            self.timer = None
            self.fire(deadline, kind)

    def fire(self, t, kind):
        if kind == "amd_timeout":
            # Decision: no verdict in time counts as "unknown"; greet as human.
            self.amd = "unknown"
            self.greet(t)
        elif kind == "beep_timeout":
            # Decision: no beep in time -> leave the message anyway.
            self.start_voicemail(t)
        elif kind == "notice_done":
            self.do_transfer(t, self.queue)
        elif kind == "transfer_timeout":
            self.transfer_result(t, "no_answer")
        elif kind == "hangup":
            self.agent_hangup(t)
        elif kind == "no_input":
            self.prompt = None
            if self.phase == "verify" and self.dtmf_buf:
                # Decision: inter-digit timeout submits what was keyed.
                self.check_pin(t, self.dtmf_buf)
            elif self.phase == "anything_else":
                # Decision: silence after the hours prompt means "nothing else".
                self.close(t, "goodbye", "completed")
            else:
                self.no_match(t)

    # ----- events --------------------------------------------------------
    def on_machine(self, t):
        self.amd = "machine"
        if not self.leave_voicemail:
            self.pending_outcome = "voicemail_skipped"
            self.agent_hangup(t)
        elif self.beep_seen:
            # The beep came before the verdict: start the message right away.
            self.start_voicemail(t)
        else:
            self.set_step("vm")
            self.phase = "vm_wait"
            self.timer = (_round(t + self.beep_timeout), "beep_timeout")

    def handle(self, ev):
        t = float(ev["t"])
        typ = ev["type"]
        phase = self.phase
        if phase == "done":
            return
        if typ == "hangup":
            if phase == "closing":
                # Decision: the outcome was already decided by the farewell.
                self.finish(t, self.pending_outcome, "caller")
            else:
                self.finish(t, "abandoned", "caller")
            return
        if phase == "detect":
            if typ == "amd":
                if ev["result"] == "machine":
                    self.on_machine(t)
                else:
                    # Decision: "unknown" is treated as a human.
                    self.amd = ev["result"]
                    self.greet(t)
            elif typ == "user" and ev.get("conf", 1.0) < self.min_conf:
                pass  # Decision: low-confidence speech is noise, not proof of a human
            elif typ == "user" or typ == "dtmf":
                self.amd = "human"
                self.greet(t)
            elif typ == "beep":
                self.beep_seen = True
            return
        if phase == "vm_wait":
            if typ == "beep":
                self.start_voicemail(t)
            return
        if phase in ("verify", "menu", "anything_else") and typ in ("user", "dtmf"):
            self.on_input(t, ev)

    def on_input(self, t, ev):
        playing = self.playing(t)
        if ev["type"] == "user":
            text = ev["text"]
            conf = ev.get("conf", 1.0)
            if _is_filler(text):
                return  # backchannel: never interrupts, never counts
            if conf < self.min_conf:
                if playing:
                    return  # low confidence cannot barge in
                self.prompt = None
                self.dtmf_buf = ""
                self.no_match(t)
                return
            if playing:
                self.interrupts.append({"t": _round(t), "prompt": self.prompt[0]})
            self.prompt = None
            self.dtmf_buf = ""
            self.on_speech(t, text)
        else:
            digit = ev["digit"]
            if playing:
                self.interrupts.append({"t": _round(t), "prompt": self.prompt[0]})
            self.prompt = None
            self.on_digit(t, digit)

    def on_speech(self, t, text):
        words = _words(text)
        if self.phase == "verify":
            digits = ""
            # Decision: "oh" means 0 only when the rest of the utterance is digits.
            others = [w for w in words if w != "oh"]
            oh_is_zero = bool(others) and all(w in NUMBER_WORDS or w.isdigit() for w in others)
            for w in words:
                if w == "oh" and oh_is_zero:
                    digits += "0"
                elif w in NUMBER_WORDS:
                    digits += NUMBER_WORDS[w]
                else:
                    digits += "".join(ch for ch in w if ch.isdigit())
            if digits:
                self.check_pin(t, digits)
            else:
                self.no_match(t)
            return
        wset = set(words)
        intents = [k for k, vocab in MENU_WORDS.items() if wset & vocab]
        if len(intents) == 1:
            self.choose(t, intents[0])
            return
        if self.phase == "anything_else" and not intents:
            said_no = bool(wset & NO_WORDS) or "that's all" in " ".join(words)
            said_yes = bool(wset & YES_WORDS)
            if said_yes and not said_no:
                self.go_menu(t)  # "yes", "yes thanks", "yes please"
                return
            if said_no and not said_yes:
                self.close(t, "goodbye", "completed")
                return
            if not said_yes and not said_no and wset & THANKS_WORDS:
                self.close(t, "goodbye", "completed")  # "thanks", "thank you"
                return
        if not intents:
            # Decision: a spoken key ("one", "press 1") picks that menu option.
            keys = [NUMBER_WORDS.get(w, w) for w in words if NUMBER_WORDS.get(w, w) in MENU_KEYS]
            if len(keys) == 1:
                self.choose(t, MENU_KEYS[keys[0]])
                return
        self.no_match(t)

    def on_digit(self, t, digit):
        if self.phase == "verify":
            if digit == "#":
                if self.dtmf_buf:
                    self.check_pin(t, self.dtmf_buf)
                    return
            elif digit == "*":
                self.dtmf_buf = ""
            else:
                self.dtmf_buf += digit
                if len(self.dtmf_buf) >= len(self.pin):
                    self.check_pin(t, self.dtmf_buf)
                    return
            self.timer = (_round(t + self.no_input), "no_input")
            return
        if digit in MENU_KEYS:
            self.choose(t, MENU_KEYS[digit])
        else:
            self.no_match(t)

    def connect(self, t):
        self.phase = "detect"
        self.set_step("detect")
        self.timer = (_round(t + self.amd_timeout), "amd_timeout")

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
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    errors = []
    if isinstance(lines, (str, bytes)):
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
    connected = False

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
        t = float(ev["t"])
        typ = ev["type"]
        if ended:
            errors.append((n, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        if typ == "connect":
            if connected:
                errors.append((n, "dup_connect"))
                continue
        elif typ != "end" and not connected:
            errors.append((n, "before_connect"))
            continue
        if typ == "transfer":
            # Check on a copy, so a rejected line never moves the real clock.
            probe = copy.deepcopy(call)
            probe.advance_for_transfer(t)
            if probe.phase != "transfer_wait":
                errors.append((n, "stray_transfer"))
                continue
        last_t = t

        if typ == "end":
            ended = True
            end_t = t
            if connected:
                call.run_timers(t, True)
            continue
        if typ == "connect":
            connected = True
            call.connect(t)
            continue
        if typ == "transfer":
            call.advance_for_transfer(t)
            call.transfer_result(t, ev["status"])
            continue
        call.run_timers(t, False)
        call.handle(ev)

    if not connected:
        call.outcome = "no_answer"
        call.ended_at = _round(end_t) if end_t is not None else (
            _round(last_t) if last_t is not None else None)
        call.hung_up_by = None
    elif call.phase != "done":
        stop = end_t if end_t is not None else last_t
        call.outcome = "incomplete"
        call.ended_at = _round(stop) if stop is not None else None
        call.hung_up_by = None
    return call.result(errors)


def _fmt_t(v):
    try:
        return "%.3f" % float(v)
    except (TypeError, ValueError, OverflowError):
        return "-" if v is None else str(v)


def summary(result: dict) -> str:
    r = result or {}
    out = ["CALL SUMMARY"]
    line = "outcome: %s" % (r.get("outcome") if r.get("outcome") is not None else "-")
    if r.get("transferred_to"):
        line += " -> %s" % r["transferred_to"]
    out.append(line)
    errors = r.get("errors") or []
    out.append("amd: %s  verified: %s  retries: %s  interrupts: %s  errors: %s" % (
        r.get("amd") if r.get("amd") is not None else "-",
        "yes" if r.get("verified") else "no",
        r.get("retries", 0) or 0,
        len(r.get("interrupts") or []),
        len(errors),
    ))
    ended = r.get("ended_at")
    ended_s = "-" if ended is None else "%.3f" % float(ended)
    by = r.get("hung_up_by")
    out.append("ended: %s  by: %s" % (ended_s, by if by is not None else "-"))
    actions = [a for a in (r.get("actions") or []) if isinstance(a, dict)]
    times = [_fmt_t(a.get("t")) for a in actions]
    # The time column is 6 wide as in the brief, wider only if a time needs it.
    w = max([6] + [len(x) for x in times])
    out.append("%*s  action    detail" % (w, "t"))
    for a, ts in zip(actions, times):
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%*s  %-8s  %s" % (w, ts, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for e in errors:
            try:
                ln, code = e[0], e[1]
            except (TypeError, IndexError, KeyError):
                continue
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
