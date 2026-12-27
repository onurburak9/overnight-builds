"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` simulates the agent's call logic against the logged
events and returns what the agent did and how the call ended.
``summary(result)`` renders that result as a fixed-layout text report.

Timing model
------------
The agent keeps one timer at a time (AMD timeout, beep timeout, no-input,
end of a prompt it must wait out, transfer timeout, its own hang-up).
Before an event at time ``t`` is handled, every wait timer due strictly before
``t`` fires (an event at exactly the deadline of a wait wins over the timer).
Timers for the agent's own scheduled actions (placing a transfer, hanging up)
fire at or before ``t``: the agent acts first, then the event is handled.  When the
log ends (``end`` event, or the last event if there is none) timers due at or
before that time fire; anything still unfinished is ``incomplete``.
"""

import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

# Prompts the caller may talk over (the agent is listening while they play).
LISTENING_PROMPTS = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")

FILLERS = {
    "uh", "uhh", "um", "umm", "uhm", "er", "erm", "ah", "hmm", "hm", "mm",
    "mmm", "mhm", "huh", "ok", "okay", "k",
}

DIGIT_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}

MENU_WORDS = {
    "billing": "billing", "bill": "billing", "bills": "billing", "payment": "billing",
    "payments": "billing",
    "cancel": "cancel", "cancellation": "cancel", "cancelling": "cancel",
    "hours": "hours", "hour": "hours", "open": "hours",
    "agent": "agent", "representative": "agent", "operator": "agent",
    "human": "agent", "person": "agent", "someone": "agent",
}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
MENU_QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done", "all"}

TEEN_WORDS = {
    "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19",
}
TENS_WORDS = {
    "twenty": "2", "thirty": "3", "forty": "4", "fifty": "5", "sixty": "6",
    "seventy": "7", "eighty": "8", "ninety": "9",
}

MAX_WRONG_PINS = 3

# Agent actions that happen at their scheduled time even if an event shares it.
AGENT_TIMERS = ("do_transfer", "hangup")


def _is_num(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # an int too large for a float
        return False


def _r(x):
    return round(float(x), 9)


def _tokens(text):
    return re.findall(r"[a-z]+|\d+", text.lower())


def _digit_runs(toks):
    """Runs of consecutive spoken/written digits, e.g. "pin is 12 34 ok 7" -> ["1234", "7"]."""
    runs, cur, i = [], "", 0
    while i < len(toks):
        tok = toks[i]
        if tok.isdigit():
            piece = tok
        elif tok in DIGIT_WORDS:
            piece = DIGIT_WORDS[tok]
        elif tok in TEEN_WORDS:
            piece = TEEN_WORDS[tok]
        elif tok in TENS_WORDS:
            nxt = toks[i + 1] if i + 1 < len(toks) else None
            if nxt in DIGIT_WORDS and nxt != "zero":
                piece = TENS_WORDS[tok] + DIGIT_WORDS[nxt]
                i += 1
            else:
                piece = TENS_WORDS[tok] + "0"
        else:
            piece = None
        if piece is None:
            if cur:
                runs.append(cur)
                cur = ""
        else:
            cur += piece
        i += 1
    if cur:
        runs.append(cur)
    return runs


def _parse(line):
    """Return (event, None) or (None, error_code)."""
    try:
        ev = json.loads(line)
    except (ValueError, TypeError, RecursionError):
        return None, "bad_json"
    if not isinstance(ev, dict):
        return None, "bad_json"
    t = ev.get("t")
    if not _is_num(t) or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return None, "bad_type"
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS:
            return None, "bad_field"
    elif typ == "user":
        if not isinstance(ev.get("text"), str):
            return None, "bad_field"
        if "conf" in ev and ev["conf"] is not None:
            c = ev["conf"]
            if not _is_num(c) or c < 0 or c > 1:
                return None, "bad_field"
    elif typ == "dtmf":
        d = ev.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return None, "bad_field"
    elif typ == "transfer":
        if ev.get("status") not in TRANSFER_STATUSES:
            return None, "bad_field"
    return ev, None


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

        self.connected = False
        self.over = False
        self.step = None
        self.step_retries = 0
        self.prompt = None          # (id, start, end) of a listening prompt
        self.timer = None           # (deadline, kind)
        self.pending_outcome = None  # outcome of a scheduled agent hang-up
        self.locked = False          # caller hang-up keeps pending_outcome
        self.wrong_pins = 0
        self.keys = ""
        self.target = None
        self.fallback_used = False
        self.hours_end = None        # when the hours prompt finished playing

    # ----- primitives -------------------------------------------------
    def enter(self, step, reset=True):
        if step != self.step:
            self.steps.append(step)
            self.step = step
        if reset:
            self.step_retries = 0

    def say(self, t, prompt, listen):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        if listen:
            end = _r(t + self.prompt_len)
            self.prompt = (prompt, t, end)
            self.timer = (_r(end + self.no_input), "no_input")
        else:
            self.prompt = None

    def transfer(self, t, to):
        t = _r(t)
        self.target = to
        self.actions.append({"t": t, "do": "transfer", "to": to})
        self.timer = (_r(t + self.transfer_timeout), "transfer_timeout")

    def agent_hangup(self, t, outcome):
        t = _r(t)
        self.actions.append({"t": t, "do": "hangup"})
        self.finish(t, outcome, "agent")

    def finish(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.over = True
        self.timer = None
        self.prompt = None

    def schedule_hangup(self, t, outcome, locked):
        self.pending_outcome = outcome
        self.locked = locked
        self.timer = (_r(t), "hangup")

    # ----- flow -------------------------------------------------------
    def connect(self, t):
        self.connected = True
        self.enter("detect")
        self.timer = (_r(t + self.amd_timeout), "amd")

    def human(self, t, how):
        self.amd = how
        self.enter("verify")
        self.say(t, "greet_verify", listen=True)

    def machine(self, t, beep_now=False):
        self.amd = "machine"
        if not self.leave_voicemail:
            self.agent_hangup(t, "voicemail_skipped")
            return
        self.enter("vm")
        if beep_now:
            self.start_vm(t)
        else:
            self.timer = (_r(t + self.beep_timeout), "beep")

    def start_vm(self, t):
        self.actions.append({"t": _r(t), "do": "say", "prompt": "voicemail"})
        self.prompt = None
        self.schedule_hangup(t + self.vm_len, "voicemail_left", locked=False)

    def goodbye(self, t, outcome):
        self.say(t, "goodbye", listen=False)
        self.schedule_hangup(t + self.prompt_len, outcome, locked=True)

    def handoff(self, t, to):
        self.enter("transfer")
        self.say(t, "transfer_notice", listen=False)
        self.target = to
        self.timer = (_r(t + self.prompt_len), "do_transfer")

    def menu(self, t, reset=True):
        self.enter("menu", reset=reset)
        self.say(t, "menu", listen=True)

    def fail(self, t):
        """Silence or no match in verify / menu / anything_else."""
        if self.step_retries >= self.max_retries:
            self.handoff(t, "front_desk")
            return
        self.retries += 1
        self.step_retries += 1
        if self.step == "verify":
            self.say(t, "retry_verify", listen=True)
        else:
            self.enter("menu", reset=False)
            self.say(t, "retry_menu", listen=True)

    def attempt(self, t, digits):
        self.keys = ""
        if digits == self.pin:
            self.verified = True
            self.menu(t)
            return
        self.wrong_pins += 1
        if self.wrong_pins >= MAX_WRONG_PINS:
            self.goodbye(t, "verify_failed")
        else:
            self.say(t, "retry_verify", listen=True)

    def transfer_result(self, t, status):
        if status == "answered":
            self.transferred_to = self.target
            self.finish(t, "transferred", None)
            return
        if not self.fallback_used:
            self.fallback_used = True
            self.transfer(t, "front_desk")
            return
        self.target = None
        self.say(t, "transfer_failed", listen=False)
        self.schedule_hangup(t + self.prompt_len, "transfer_failed", locked=True)

    # ----- timers -----------------------------------------------------
    def fire_until(self, t, inclusive):
        guard = 0
        while self.timer is not None and not self.over and guard < 10000:
            deadline, kind = self.timer
            if deadline > t or (deadline == t and not inclusive and kind not in AGENT_TIMERS):
                break
            guard += 1
            self.timer = None
            self.fire(deadline, kind)

    def fire(self, d, kind):
        if kind == "amd":
            self.human(d, "unknown")
        elif kind == "beep":
            self.start_vm(d)
        elif kind == "no_input":
            self.prompt = None
            if self.step == "verify" and self.keys:
                self.attempt(d, self.keys)
            else:
                self.fail(d)
        elif kind == "do_transfer":
            self.transfer(d, self.target)
        elif kind == "transfer_timeout":
            self.transfer_result(d, "no_answer")
        elif kind == "hangup":
            self.agent_hangup(d, self.pending_outcome)

    # ----- events -----------------------------------------------------
    def handle(self, ev):
        t = _r(ev["t"])
        typ = ev["type"]
        if self.over:
            return
        if typ == "hangup":
            if self.locked and self.timer and self.timer[1] == "hangup":
                outcome = self.pending_outcome
            elif (self.hours_end is not None and t >= self.hours_end
                  and self.step in ("anything_else", "menu")):
                outcome = "completed"  # the caller heard the hours they asked for
            else:
                outcome = "abandoned"
            self.finish(t, outcome, "caller")
            return
        if self.step == "detect":
            if typ == "amd":
                if ev["result"] == "machine":
                    self.machine(t)
                else:
                    self.human(t, ev["result"])
            elif typ == "beep":
                self.machine(t, beep_now=True)
            elif typ in ("user", "dtmf"):
                self.human(t, "human")
            return
        if self.step == "vm":
            if typ == "beep" and self.timer and self.timer[1] == "beep":
                self.timer = None
                self.start_vm(t)
            return
        if self.step == "transfer":
            if typ == "transfer":
                self.timer = None
                self.transfer_result(t, ev["status"])
            return
        if typ == "user":
            self.user(t, ev)
        elif typ == "dtmf":
            self.dtmf(t, ev["digit"])

    def listening(self):
        return (self.step in ("verify", "menu", "anything_else") and self.timer is not None
                and self.timer[1] == "no_input")

    def take_input(self, t):
        """Input accepted: record a barge-in and stop the prompt and timer."""
        if self.prompt is not None and self.prompt[1] <= t < self.prompt[2]:
            self.interrupts.append({"t": t, "prompt": self.prompt[0]})
        self.prompt = None
        self.timer = None

    def user(self, t, ev):
        if not self.listening():
            return
        text = ev["text"]
        conf = ev.get("conf")
        low = conf is not None and conf < self.min_conf
        toks = _tokens(text)
        filler = all(tok in FILLERS for tok in toks)
        playing = self.prompt is not None and self.prompt[1] <= t < self.prompt[2]
        if filler:
            return
        if low:
            if playing:
                return
            self.take_input(t)
            self.fail(t)
            return
        self.take_input(t)
        if self.step == "verify":
            runs = _digit_runs(toks)
            exact = [r for r in runs if len(r) == len(self.pin)]
            joined = "".join(runs)
            if exact:
                digits = exact[0]
            elif joined and self.keys and len(self.keys + joined) == len(self.pin):
                digits = self.keys + joined  # keyed the start, spoke the rest
            else:
                digits = joined
            if digits:
                self.attempt(t, digits)
            else:
                self.keys = ""
                self.fail(t)
            return
        intent = None
        for tok in toks:
            if tok in MENU_WORDS:
                intent = MENU_WORDS[tok]
                break
        if intent is None and self.step == "anything_else":
            if any(tok in NO_WORDS for tok in toks):
                self.goodbye(t, "completed")
                return
            if any(tok in YES_WORDS for tok in toks):
                self.menu(t, reset=False)
                return
        self.choose(t, intent)

    def dtmf(self, t, digit):
        if not self.listening():
            return
        self.take_input(t)
        if self.step == "verify":
            if digit.isdigit():
                self.keys += digit
                if len(self.keys) >= len(self.pin):
                    self.attempt(t, self.keys)
                else:
                    self.timer = (_r(t + self.no_input), "no_input")
            elif digit == "#":
                if self.keys:
                    self.attempt(t, self.keys)
                else:
                    self.fail(t)
            else:  # "*" clears what was keyed so far
                self.keys = ""
                self.timer = (_r(t + self.no_input), "no_input")
            return
        self.choose(t, MENU_KEYS.get(digit))

    def choose(self, t, intent):
        if intent is None:
            self.fail(t)
        elif intent == "hours":
            # Same menu stage: the re-prompt count is not reset by asking for the hours.
            self.enter("anything_else", reset=False)
            self.say(t, "hours", listen=True)
            self.hours_end = self.prompt[2]
        else:
            self.handoff(t, MENU_QUEUES[intent])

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
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf, prompt_len,
                 vm_len, transfer_timeout, pin, leave_voicemail)
    errors = []
    last_t = None
    end_t = None
    seen_t = None   # latest time of any well-formed event, kept for a no_answer end time
    if lines is None:
        lines = []
    elif isinstance(lines, (str, bytes)):
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except TypeError:
        lines = []

    for n, raw in enumerate(lines, 1):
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
        t = _r(ev["t"])
        typ = ev["type"]
        if end_t is None and (seen_t is None or t > seen_t):
            seen_t = t
        if end_t is not None:
            errors.append((n, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        if typ == "end":
            end_t = t
            last_t = t
            continue
        if typ == "connect":
            if call.connected:
                errors.append((n, "dup_connect"))
                continue
            last_t = t
            call.connect(t)
            continue
        if not call.connected:
            errors.append((n, "before_connect"))
            continue
        last_t = t
        call.fire_until(t, inclusive=False)
        if typ == "transfer" and (call.over or call.step != "transfer" or call.timer is None
                                  or call.timer[1] != "transfer_timeout"):
            errors.append((n, "stray_transfer"))
            continue
        call.handle(ev)

    final_t = end_t if end_t is not None else last_t
    if not call.connected:
        call.outcome = "no_answer"
        call.ended_at = end_t if end_t is not None else seen_t
    elif not call.over:
        call.fire_until(final_t, inclusive=True)
        if not call.over:
            call.outcome = "incomplete"
            call.ended_at = final_t
            call.timer = None
    return call.result(errors)


def _fmt_t(t):
    return "-" if t is None else "%.3f" % t


def summary(result: dict) -> str:
    out = ["CALL SUMMARY"]
    outcome = result.get("outcome") or "-"
    line = "outcome: %s" % outcome
    if result.get("transferred_to"):
        line += " -> %s" % result["transferred_to"]
    out.append(line)
    errors = result.get("errors") or []
    out.append("amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
        result.get("amd") or "-",
        "yes" if result.get("verified") else "no",
        result.get("retries") or 0,
        len(result.get("interrupts") or []),
        len(errors),
    ))
    out.append("ended: %s  by: %s" % (_fmt_t(result.get("ended_at")),
                                      result.get("hung_up_by") or "-"))
    actions = result.get("actions") or []
    times = ["%.3f" % (a.get("t") or 0.0) for a in actions]
    w = max([6] + [len(x) for x in times])
    out.append("%*s  %-8s  %s" % (w, "t", "action", "detail"))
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
        for ln, code in errors:
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
