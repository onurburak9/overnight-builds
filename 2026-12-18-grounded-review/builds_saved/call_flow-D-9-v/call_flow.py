"""Replay one outbound voice-agent call from its JSON Lines event log.

Public API: run_call(lines, ...) -> dict and summary(result) -> str.

Decisions the brief leaves open (kept consistent throughout):
- Time is virtual. A timer (AMD wait, beep wait, no-input, end of a prompt, transfer
  timeout) fires only if its deadline is strictly before the next event's time, so an
  event exactly at a deadline wins. At the end of the log, timers due at or before the
  end time still fire. Without an `end` line the log is treated as ending at its last
  accepted event.
- AMD `unknown`, or no AMD result within `amd_timeout`, is handled like a human
  (greeting), with amd recorded as "unknown". A person speaking or keying first makes
  amd "human". A beep while still detecting means a machine.
- For a machine with leave_voicemail off the agent hangs up at once (voicemail_skipped).
  If no beep comes within `beep_timeout` the voicemail is left at the timeout.
- The no-input timer starts when a prompt finishes (prompt_len after it starts).
- Fillers ("uh", "ok", ...) are ignored everywhere. Low-confidence speech is ignored
  while a prompt plays and counts as "no match" once the prompt has finished.
- DTMF always barges in, and counts as an interrupt like speech.
- Clear speech or DTMF over transfer_notice, goodbye or transfer_failed is recorded as an
  interrupt; the call then goes on as it would have (transfer or hangup when the prompt's
  time is up).
- A wrong PIN re-prompts with retry_verify; the third wrong PIN says goodbye and hangs up
  (verify_failed). Silence / no match re-prompt up to max_retries times per step, then
  hand off to front_desk. `retries` counts every retry_* prompt spoken.
- After "hours" the agent waits in `anything_else`: a menu choice is acted on, "yes"
  replays the menu, "no" says goodbye (completed), silence or anything else re-prompts
  with retry_menu (back in the menu step).
- A transfer to billing/retention that fails falls back to front_desk once; a failed
  front_desk transfer is final: transfer_failed prompt, then hangup.
- A caller hangup before the agent has decided the call is `abandoned`; during a closing
  prompt it keeps the decided outcome but hung_up_by becomes "caller".
- A call whose log ends before the agent finished (including a pending hangup) is
  `incomplete`; a log with no accepted connect is `no_answer`.
"""

import json
import math
import re

TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

FILLERS = {
    "uh", "uhh", "um", "umm", "uhm", "er", "erm", "ah", "ahh", "hm", "hmm", "mm",
    "mhm", "mmhmm", "ok", "okay", "k", "uh-huh", "uhhuh",
}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please", "yea", "correct", "affirmative"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done", "that's", "thats"}
NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
AGENT_WORDS = {
    "agent", "agents", "representative", "rep", "person", "human", "operator",
    "someone", "somebody", "staff", "desk",
}
HOURS_WORDS = {"hours", "hour", "open", "opening", "times"}
BILLING_WORDS = {"payment", "payments", "pay", "invoice", "invoices", "charge", "charges",
                 "balance"}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}


def _r(x):
    return round(float(x), 6)


def _tokens(text):
    return re.findall(r"[a-z0-9']+(?:-[a-z]+)?", text.lower())


def _is_filler(text):
    toks = _tokens(text)
    return not toks or all(tok.strip("'") in FILLERS for tok in toks)


def _intent(text):
    for tok in _tokens(text):
        tok = tok.strip("'")
        if tok.startswith("bill") or tok in BILLING_WORDS:
            return "billing"
        if tok.startswith("cancel"):
            return "cancel"
        if tok in HOURS_WORDS:
            return "hours"
        if tok in AGENT_WORDS:
            return "agent"
    return None


def _yes_no(text):
    toks = [tok.strip("'") for tok in _tokens(text)]
    if any(tok in NO_WORDS for tok in toks):
        return "no"
    if any(tok in YES_WORDS for tok in toks):
        return "yes"
    return None


def _spoken_digits(text):
    out = []
    for tok in _tokens(text):
        if tok in NUMBER_WORDS:
            out.append(NUMBER_WORDS[tok])
        else:
            out.extend(re.findall(r"[0-9]", tok))
    return "".join(out)


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _parse(raw):
    """Return ("skip", None), (code, None) or (None, event)."""
    if not isinstance(raw, str):
        if isinstance(raw, bytes):
            try:
                raw = raw.decode("utf-8")
            except Exception:
                return "bad_json", None
        else:
            return "bad_json", None
    s = raw.strip()
    if not s or s.startswith("#"):
        return "skip", None
    try:
        ev = json.loads(s)
    except Exception:
        return "bad_json", None
    if not isinstance(ev, dict):
        return "bad_json", None
    t = ev.get("t")
    if not _is_num(t) or not math.isfinite(t) or t < 0:
        return "bad_t", None
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in TYPES:
        return "bad_type", None
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS:
            return "bad_field", None
    elif typ == "user":
        if not isinstance(ev.get("text"), str):
            return "bad_field", None
        conf = ev.get("conf")
        if conf is not None and (not _is_num(conf) or not math.isfinite(conf)
                                 or conf < 0 or conf > 1):
            return "bad_field", None
    elif typ == "dtmf":
        d = ev.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return "bad_field", None
    elif typ == "transfer":
        if ev.get("status") not in TRANSFER_STATUSES:
            return "bad_field", None
    ev = dict(ev)
    ev["t"] = float(t)
    return None, ev


class _Call:
    def __init__(self, p):
        self.p = p
        self.state = None  # detect vm_wait vm_play listen notice xfer closing done
        self.step = None
        self.steps = []
        self.actions = []
        self.interrupts = []
        self.retries = 0
        self.amd = None
        self.verified = False
        self.transferred_to = None
        self.outcome = None
        self.ended_at = None
        self.hung_up_by = None
        self.deadline = None
        self.prompt = None
        self.prompt_end = None
        self.interruptible = False
        self.step_retries = 0
        self.wrong_pins = 0
        self.buf = ""
        self.target = None
        self.fallback_used = False
        self.pending_outcome = None

    # ---- basic moves -------------------------------------------------------
    def set_step(self, s):
        if not self.steps or self.steps[-1] != s:
            self.steps.append(s)
        if s != self.step:
            self.step_retries = 0
        self.step = s

    def say(self, t, prompt, interruptible):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = _r(t + self.p["prompt_len"])
        self.interruptible = interruptible

    def listen(self, t, prompt):
        self.say(t, prompt, True)
        self.state = "listen"
        self.deadline = _r(self.prompt_end + self.p["no_input"])

    def hangup(self, t, outcome):
        t = _r(t)
        self.actions.append({"t": t, "do": "hangup"})
        self.finish(t, outcome, "agent")

    def finish(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.state = "done"
        self.deadline = None

    def goodbye(self, t, outcome, prompt="goodbye"):
        self.say(t, prompt, False)
        self.state = "closing"
        self.pending_outcome = outcome
        self.deadline = self.prompt_end

    # ---- phases ------------------------------------------------------------
    def connect(self, t):
        self.set_step("detect")
        self.state = "detect"
        self.deadline = _r(t + self.p["amd_timeout"])

    def start_human(self, t):
        self.set_step("verify")
        self.listen(t, "greet_verify")

    def machine(self, t):
        self.amd = "machine"
        self.set_step("vm")
        if not self.p["leave_voicemail"]:
            self.hangup(t, "voicemail_skipped")
        else:
            self.state = "vm_wait"
            self.deadline = _r(t + self.p["beep_timeout"])

    def leave_vm(self, t):
        self.say(t, "voicemail", False)
        self.state = "vm_play"
        self.deadline = _r(t + self.p["vm_len"])

    def handoff(self, t, target):
        self.set_step("transfer")
        self.target = target
        self.say(t, "transfer_notice", False)
        self.state = "notice"
        self.deadline = self.prompt_end

    def do_transfer(self, t):
        t = _r(t)
        self.actions.append({"t": t, "do": "transfer", "to": self.target})
        self.state = "xfer"
        self.deadline = _r(t + self.p["transfer_timeout"])

    def transfer_failed(self, t):
        if self.target != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.target = "front_desk"
            self.do_transfer(t)
        else:
            self.goodbye(t, "transfer_failed", prompt="transfer_failed")

    def reprompt(self, t, silence):
        # Silence and no match after the `hours` prompt both re-prompt with retry_menu
        # (SPEC: "On silence (`no_input` after a prompt) or no match, re-prompt").
        if self.step == "anything_else":
            self.set_step("menu")
        if self.step_retries < self.p["max_retries"]:
            self.step_retries += 1
            self.retries += 1
            self.listen(t, "retry_verify" if self.step == "verify" else "retry_menu")
        else:
            self.handoff(t, "front_desk")

    def attempt(self, t, digits):
        self.buf = ""
        if digits == self.p["pin"]:
            self.verified = True
            self.set_step("menu")
            self.listen(t, "menu")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.goodbye(t, "verify_failed")
        else:
            self.retries += 1
            self.listen(t, "retry_verify")

    def choose(self, t, intent):
        if intent == "hours":
            self.set_step("anything_else")
            self.listen(t, "hours")
        else:
            self.handoff(t, QUEUES[intent])

    # ---- time and events ---------------------------------------------------
    def advance(self, t, inclusive=False):
        guard = 0
        while (self.state not in (None, "done") and self.deadline is not None
               and (self.deadline < t or (inclusive and self.deadline <= t))):
            guard += 1
            if guard > 100000:
                break
            self.timeout(self.deadline)

    def timeout(self, d):
        st = self.state
        if st == "detect":
            self.amd = "unknown"
            self.start_human(d)
        elif st == "vm_wait":
            self.leave_vm(d)
        elif st == "vm_play":
            self.hangup(d, "voicemail_left")
        elif st == "listen":
            if self.step == "verify" and self.buf:
                self.attempt(d, self.buf)
            else:
                self.reprompt(d, silence=True)
        elif st == "notice":
            self.do_transfer(d)
        elif st == "xfer":
            self.transfer_failed(d)
        elif st == "closing":
            self.hangup(d, self.pending_outcome)
        else:
            self.deadline = None

    def event(self, ev):
        """Apply one accepted event. Returns an error code or None."""
        typ, t = ev["type"], ev["t"]
        if typ == "transfer":
            if self.state != "xfer":
                return "stray_transfer"
            if ev["status"] == "answered":
                self.transferred_to = self.target
                self.finish(t, "transferred", None)
            else:
                self.transfer_failed(t)
            return None
        if self.state == "done":
            return None
        if typ == "hangup":
            outcome = self.pending_outcome if self.state == "closing" else "abandoned"
            self.finish(t, outcome, "caller")
        elif typ == "amd":
            if self.state == "detect":
                if ev["result"] == "machine":
                    self.machine(t)
                else:
                    self.amd = ev["result"]
                    self.start_human(t)
        elif typ == "beep":
            if self.state == "detect":
                self.machine(t)
                if self.state == "vm_wait":
                    self.leave_vm(t)
            elif self.state == "vm_wait":
                self.leave_vm(t)
        elif typ in ("user", "dtmf"):
            if self.state == "detect":
                if typ == "user" and not ev["text"].strip():
                    return None
                self.amd = "human"
                self.start_human(t)
            elif self.state == "listen":
                self.on_input(ev)
            elif self.state in ("notice", "closing"):
                self.on_talkover(ev)
        return None

    def on_talkover(self, ev):
        """Caller input over transfer_notice / goodbye / transfer_failed.

        SPEC: "the caller can talk over them, but "uh" / "ok" or low-confidence speech
        shouldn't interrupt". The interrupt is recorded with the same filter as in the
        listening prompts; what the call does next is unchanged (the prompt's own timer
        still runs), because the spec does not say what such an interrupt should do.
        """
        t = ev["t"]
        if not t < self.prompt_end:
            return
        if ev["type"] == "user":
            conf = ev.get("conf")
            conf = 1.0 if conf is None else conf
            if _is_filler(ev["text"]) or conf < self.p["min_conf"]:
                return
        self.interrupts.append({"t": _r(t), "prompt": self.prompt})
        self.prompt_end = _r(t)

    def on_input(self, ev):
        t = ev["t"]
        during = self.interruptible and t < self.prompt_end
        if ev["type"] == "user":
            text = ev["text"]
            conf = ev.get("conf")
            conf = 1.0 if conf is None else conf
            if _is_filler(text):
                return
            if conf < self.p["min_conf"]:
                if not during:
                    self.reprompt(t, silence=False)
                return
            if during:
                self.interrupts.append({"t": _r(t), "prompt": self.prompt})
                self.prompt_end = _r(t)
            self.on_speech(t, text)
        else:
            if during:
                self.interrupts.append({"t": _r(t), "prompt": self.prompt})
                self.prompt_end = _r(t)
            self.on_digit(t, ev["digit"])

    def on_speech(self, t, text):
        if self.step == "verify":
            self.buf = ""
            digits = _spoken_digits(text)
            if digits:
                self.attempt(t, digits)
            else:
                self.reprompt(t, silence=False)
            return
        intent = _intent(text)
        if intent:
            self.choose(t, intent)
            return
        if self.step == "anything_else":
            yn = _yes_no(text)
            if yn == "no":
                self.goodbye(t, "completed")
                return
            if yn == "yes":
                self.set_step("menu")
                self.listen(t, "menu")
                return
        self.reprompt(t, silence=False)

    def on_digit(self, t, d):
        if self.step == "verify":
            if d == "*":
                self.buf = ""
                self.deadline = _r(t + self.p["no_input"])
            elif d == "#":
                if self.buf:
                    self.attempt(t, self.buf)
                else:
                    self.reprompt(t, silence=False)
            else:
                self.buf += d
                if len(self.buf) >= len(self.p["pin"]):
                    self.attempt(t, self.buf)
                else:
                    self.deadline = _r(t + self.p["no_input"])
            return
        intent = MENU_KEYS.get(d)
        if intent:
            self.choose(t, intent)
        else:
            self.reprompt(t, silence=False)


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2,
             min_conf=0.6, prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    params = {
        "amd_timeout": float(amd_timeout), "beep_timeout": float(beep_timeout),
        "no_input": float(no_input), "max_retries": int(max_retries),
        "min_conf": float(min_conf), "prompt_len": float(prompt_len),
        "vm_len": float(vm_len), "transfer_timeout": float(transfer_timeout),
        "pin": str(pin), "leave_voicemail": bool(leave_voicemail),
    }
    call = _Call(params)
    errors = []
    if isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    try:
        lines = list(lines) if lines is not None else []
    except Exception:
        lines = []

    last_t = None
    end_t = None
    connected = False
    for idx, raw in enumerate(lines, 1):
        try:
            code, ev = _parse(raw)
        except Exception:
            code, ev = "bad_json", None
        if code == "skip":
            continue
        if code:
            errors.append((idx, code))
            continue
        t, typ = ev["t"], ev["type"]
        if end_t is not None:
            errors.append((idx, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((idx, "out_of_order"))
            continue
        if typ == "connect":
            if connected:
                errors.append((idx, "dup_connect"))
                continue
        elif not connected and typ != "end":
            errors.append((idx, "before_connect"))
            continue
        last_t = t
        try:
            if typ == "end":
                end_t = t
                call.advance(t, inclusive=True)
            elif typ == "connect":
                connected = True
                call.connect(t)
            else:
                call.advance(t)
                err = call.event(ev)
                if err:
                    errors.append((idx, err))
        except Exception:  # never crash on a messy log
            pass

    if end_t is None and last_t is not None:
        try:
            call.advance(last_t, inclusive=True)
        except Exception:
            pass

    if call.state == "done":
        outcome, ended_at, by = call.outcome, call.ended_at, call.hung_up_by
    else:
        outcome = "incomplete" if connected else "no_answer"
        ended_at = end_t if end_t is not None else last_t
        by = None

    return {
        "outcome": outcome,
        "ended_at": ended_at,
        "hung_up_by": by,
        "amd": call.amd,
        "verified": call.verified,
        "transferred_to": call.transferred_to,
        "steps": list(call.steps),
        "actions": list(call.actions),
        "interrupts": list(call.interrupts),
        "retries": call.retries,
        "errors": errors,
    }


def _fmt_t(t):
    try:
        return "%.3f" % float(t)
    except Exception:
        return "-"


def summary(result: dict) -> str:
    r = result or {}
    outcome = r.get("outcome") or "-"
    if r.get("transferred_to"):
        outcome = "%s -> %s" % (outcome, r["transferred_to"])
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        "outcome: %s" % outcome,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            r.get("amd") or "-", "yes" if r.get("verified") else "no",
            r.get("retries", 0), len(r.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (
            _fmt_t(r["ended_at"]) if r.get("ended_at") is not None else "-",
            r.get("hung_up_by") or "-"),
        "%6s  %-10s%s" % ("t", "action", "detail"),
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
        except Exception:
            ts = "%6s" % "-"
        out.append(("%s  %-10s%s" % (ts, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for line_no, code in errors:
            out.append("  line %s: %s" % (line_no, code))
    else:
        out.append("errors: none")
    return "\n".join(out)
