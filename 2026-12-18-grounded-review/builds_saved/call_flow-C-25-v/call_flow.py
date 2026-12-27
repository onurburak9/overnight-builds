"""Replay an outbound voice agent's call logic from one call's JSON Lines event log.

Public API: run_call(lines, ...) -> dict and summary(result) -> str.
Standard library only.
"""

import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#ABCD"

# Prompts the caller may talk over (they wait for an answer).
INPUT_PROMPTS = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")

QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}

FILLER_WORDS = {"uh", "um", "umm", "uhm", "er", "erm", "ah", "hm", "hmm", "mm", "mhm",
                "huh", "ok", "okay"}
# "oh"/"o" read as zero inside a run of digits ("one two oh four"), but a lone "oh" is a hesitation.
FILLER_ONLY_WORDS = FILLER_WORDS | {"oh", "o"}
DIGIT_WORDS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3",
               "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done"}
CLOSING_PHRASES = ("thats all", "thats it", "nothing else", "all set", "im good", "im done")
AGENT_WORDS = {"agent", "representative", "rep", "operator", "human", "person",
               "someone", "somebody"}
HOURS_WORDS = {"hours", "hour", "open", "opening", "close", "closing"}
BILLING_WORDS = {"bill", "bills", "billing", "billed", "payment", "payments", "pay", "invoice",
                 "invoices"}
# Words a caller wraps around a spoken key ("press 2", "one please"); they don't block the key.
KEY_WRAP_WORDS = {"press", "pressing", "option", "number", "please", "key", "the", "i", "want",
                  "choose", "pick", "select", "for"}


def _r(x):
    return round(float(x), 6)


def _tokens(text):
    text = text.lower().replace("'", "").replace("\u2019", "")
    return re.findall(r"[a-z0-9]+", text)


def _is_filler(text):
    toks = _tokens(text)
    return all(tok in FILLER_ONLY_WORDS for tok in toks)  # empty speech counts as filler


def _digits(text):
    """Digits spoken in the text (digit characters and number words), in order."""
    out = []
    for tok in _tokens(text):
        if tok.isdigit():
            out.append(tok)
        elif tok in DIGIT_WORDS:
            out.append(DIGIT_WORDS[tok])
    return "".join(out)


def _menu_intent(text):
    toks = _tokens(text)
    digit_toks = [tok for tok in toks if tok.isdigit() or tok in DIGIT_WORDS]
    if toks and len(digit_toks) == len(toks):
        d = _digits(text)
        return MENU_KEYS.get(d) if len(d) == 1 else None
    found = set()
    account = "account" in toks
    for tok in toks:
        if tok in BILLING_WORDS:
            found.add("billing")
        elif tok.startswith("cancel"):
            found.add("cancel")
        elif tok in ("close", "closing") and account:
            found.add("cancel")  # "close my account" means cancel, not opening hours
        elif tok in HOURS_WORDS:
            found.add("hours")
        elif tok in AGENT_WORDS:
            found.add("agent")
    # A single spoken key wrapped in a few words ("press 2", "one please"). A lone "oh"/"o" is
    # too often a hesitation to count as key 0 here.
    keys = [tok for tok in digit_toks if tok not in ("oh", "o")]
    if not found and len(keys) == 1 and len(digit_toks) == 1 and all(
            tok in KEY_WRAP_WORDS or tok in FILLER_WORDS for tok in toks if tok != keys[0]):
        return MENU_KEYS.get(_digits(keys[0]))
    return found.pop() if len(found) == 1 else None


def _is_number(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:  # an int too large for a float
        return False


def _check_fields(ev):
    typ = ev["type"]
    if typ == "amd":
        return ev.get("result") in AMD_RESULTS
    if typ == "user":
        if not isinstance(ev.get("text"), str):
            return False
        if "conf" in ev and ev["conf"] is not None:
            c = ev["conf"]
            if not _is_number(c) or c < 0 or c > 1:
                return False
        return True
    if typ == "dtmf":
        d = ev.get("digit")
        if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 9:
            ev["digit"] = str(d)
            return True
        return isinstance(d, str) and len(d) == 1 and d in DTMF_DIGITS
    if typ == "transfer":
        return ev.get("status") in TRANSFER_STATUSES
    return True


def _parse(lines):
    if isinstance(lines, (str, bytes)):
        lines = lines.splitlines()
    try:
        lines = iter(lines or [])
    except TypeError:  # not a list of lines at all: nothing to replay
        lines = iter([])
    events, errors = [], []
    last_t = None
    seen_end = seen_connect = False
    for n, raw in enumerate(lines, start=1):
        if isinstance(raw, bytes):
            try:
                raw = raw.decode("utf-8")
            except UnicodeDecodeError:
                errors.append((n, "bad_json"))
                continue
        if not isinstance(raw, str):
            errors.append((n, "bad_json"))
            continue
        s = raw.strip().lstrip("\ufeff").strip()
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
        t = ev.get("t")
        if not _is_number(t) or t < 0:
            errors.append((n, "bad_t"))
            continue
        if ev.get("type") not in EVENT_TYPES:
            errors.append((n, "bad_type"))
            continue
        if not _check_fields(ev):
            errors.append((n, "bad_field"))
            continue
        if seen_end:
            errors.append((n, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        typ = ev["type"]
        if typ == "connect":
            if seen_connect:
                errors.append((n, "dup_connect"))
                continue
            seen_connect = True
        elif typ != "end" and not seen_connect:
            errors.append((n, "before_connect"))
            continue
        if typ == "end":
            seen_end = True
        ev["t"] = float(t)
        ev["_line"] = n
        last_t = t
        events.append(ev)
    return events, errors


class _Call:
    def __init__(self, p):
        self.p = p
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

        self.connected = False
        self.finished = False
        self.mode = None          # detect, vm_wait, vm_play, input, notice, transfer, closing
        self.step = None
        self.timer = None         # (deadline, kind)
        self.prompt = None        # prompt currently playing
        self.prompt_end = None
        self.after_prompt = None  # input, transfer, hangup
        self.pending = None       # outcome decided, waiting for the agent's hangup
        self.step_retries = 0
        self.wrong_pins = 0
        self.buffer = ""
        self.target = None
        self.tried = set()

    # ---- helpers -------------------------------------------------------
    def _enter(self, step):
        if self.step != step:
            self.steps.append(step)
            self.step = step
            self.step_retries = 0

    def _say(self, t, prompt, after, length=None):
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = _r(t + (self.p["prompt_len"] if length is None else length))
        self.after_prompt = after
        self.timer = (self.prompt_end, "prompt_end")

    def _finish(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.finished = True
        self.timer = None
        self.prompt = None
        self.mode = "done"

    def _agent_hangup(self, t):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self._finish(t, self.pending, "agent")

    def _close(self, t, outcome, prompt="goodbye"):
        self.pending = outcome
        self.mode = "closing"
        self._say(t, prompt, "hangup")

    def _ask(self, t, prompt):
        self.mode = "input"
        self.buffer = ""
        self._say(t, prompt, "input")

    def _start_human(self, t):
        self._enter("verify")
        self._ask(t, "greet_verify")

    def _start_transfer(self, t, intent):
        self._enter("transfer")
        self.mode = "notice"
        self.target = QUEUES[intent]
        self._say(t, "transfer_notice", "transfer")

    def _do_transfer(self, t, target):
        self.target = target
        self.tried.add(target)
        self.mode = "transfer"
        self.prompt = None
        self.actions.append({"t": _r(t), "do": "transfer", "to": target})
        self.timer = (_r(t + self.p["transfer_timeout"]), "transfer_timeout")

    def _transfer_failed(self, t):
        if self.target != "front_desk" and "front_desk" not in self.tried:
            self._do_transfer(t, "front_desk")
        else:
            self._close(t, "transfer_failed", prompt="transfer_failed")

    def _fail(self, t, kind):
        """Silence (kind 'silence') or no match at an input step."""
        if self.step_retries >= self.p["max_retries"]:
            self._start_transfer(t, "agent")
            return
        self.step_retries += 1
        self.retries += 1
        self._ask(t, "retry_verify" if self.step == "verify" else "retry_menu")

    def _check_pin(self, t, digits):
        self.buffer = ""
        if digits == self.p["pin"]:
            self.verified = True
            self._enter("menu")
            self._ask(t, "menu")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self._close(t, "verify_failed")
        else:
            # Always re-prompt after a wrong PIN (the caller gets three tries), and count it
            # toward the step's max_retries so later silence or no-match hands off sooner.
            self.step_retries += 1
            self.retries += 1
            self._ask(t, "retry_verify")

    def _choose(self, t, intent):
        if intent == "hours":
            self._enter("anything_else")
            self._ask(t, "hours")
        else:
            self._start_transfer(t, intent)

    # ---- timers --------------------------------------------------------
    def _fire(self):
        deadline, kind = self.timer
        self.timer = None
        if kind == "amd_timeout":
            self.amd = "unknown"
            self._start_human(deadline)
        elif kind == "beep_timeout":
            self._voicemail(deadline)
        elif kind == "prompt_end":
            self.prompt = None
            if self.after_prompt == "input":
                self.timer = (_r(deadline + self.p["no_input"]), "no_input")
            elif self.after_prompt == "transfer":
                self._do_transfer(deadline, self.target)
            else:
                self._agent_hangup(deadline)
        elif kind == "no_input":
            self.buffer = ""
            self._fail(deadline, "silence")
        elif kind == "transfer_timeout":
            self._transfer_failed(deadline)

    def _voicemail(self, t):
        self.mode = "vm_play"
        self.pending = "voicemail_left"
        self._say(t, "voicemail", "hangup", length=self.p["vm_len"])

    # ---- events --------------------------------------------------------
    def run(self, events):
        last_t = None
        for ev in events:
            t, typ = ev["t"], ev["type"]
            last_t = t
            if not self.finished:
                while self.timer and not self.finished and self._due(t, typ):
                    self._fire()
            if typ == "transfer" and (self.finished or self.mode != "transfer"):
                self.errors.append((ev["_line"], "stray_transfer"))
                continue
            if self.finished:
                continue
            self._handle(ev)
        if not self.finished:
            self.outcome = "incomplete" if self.connected else "no_answer"
            self.ended_at = _r(last_t) if last_t is not None else None

    def _due(self, t, typ):
        """Should the pending timer fire before an event of type typ at time t?

        Ties: caller input, amd, beep and hangup at a deadline beat the timeout. `end` at a
        deadline loses to it. A transfer status at a deadline loses to a prompt ending (the
        transfer starts first) but beats the transfer's own timeout (the status is that leg's).
        """
        deadline, kind = self.timer
        if deadline < t:
            return True
        if deadline > t:
            return False
        if typ == "end":
            return True
        return typ == "transfer" and kind != "transfer_timeout"

    def _handle(self, ev):
        t, typ = ev["t"], ev["type"]
        if typ == "end":
            self._finish(t, "incomplete" if self.connected else "no_answer", None)
            return
        if typ == "connect":
            self.connected = True
            self._enter("detect")
            self.mode = "detect"
            self.timer = (_r(t + self.p["amd_timeout"]), "amd_timeout")
            return
        if typ == "hangup":
            outcome = self.pending or "abandoned"
            if self.mode == "vm_play" and t < self.prompt_end:
                outcome = "abandoned"  # cut off before the message finished
            self._finish(t, outcome, "caller")
            return
        if typ == "transfer":
            if ev["status"] == "answered":
                self.transferred_to = self.target
                self._finish(t, "transferred", None)
            else:
                self.timer = None
                self._transfer_failed(t)
            return
        if self.mode == "detect":
            if typ == "amd":
                self.amd = ev["result"]
                if ev["result"] == "machine":
                    self._enter("vm")
                    if self.p["leave_voicemail"]:
                        self.mode = "vm_wait"
                        self.timer = (_r(t + self.p["beep_timeout"]), "beep_timeout")
                    else:
                        self.pending = "voicemail_skipped"
                        self._agent_hangup(t)
                else:
                    self._start_human(t)
            elif typ in ("user", "dtmf"):
                if typ == "user" and (_is_filler(ev["text"]) or self._low(ev)):
                    return  # "uh" or noise: not a reason to call it human
                self.amd = "human"
                self._start_human(t)
            return
        if self.mode == "vm_wait":
            if typ == "beep":
                self._voicemail(t)
            return
        if self.mode == "input" and typ in ("user", "dtmf"):
            self._input(ev)

    def _low(self, ev):
        conf = ev.get("conf")
        return conf is not None and conf < self.p["min_conf"]

    def _input(self, ev):
        t, typ = ev["t"], ev["type"]
        playing = self.prompt is not None and t < self.prompt_end
        if typ == "user":
            text = ev["text"]
            low = self._low(ev)
            if _is_filler(text) or (low and playing):
                return  # not a turn: no barge-in, no reset of the silence timer
        if playing:
            self.interrupts.append({"t": _r(t), "prompt": self.prompt})
        self.prompt = None
        self.timer = None
        if typ == "user":
            if low:
                self._fail(t, "nomatch")
            elif self.step == "verify":
                d = _digits(text)
                if len(d) == 4:
                    self._check_pin(t, d)
                else:
                    self._fail(t, "nomatch")
            elif self.step == "menu":
                intent = _menu_intent(text)
                if intent:
                    self._choose(t, intent)
                else:
                    self._fail(t, "nomatch")
            else:  # anything_else
                intent = _menu_intent(text)
                toks = set(_tokens(text))
                joined = " ".join(_tokens(text))
                closing = any(re.search(r"\b%s\b" % ph, joined) for ph in CLOSING_PHRASES)
                yes, no = bool(toks & YES_WORDS), bool(toks & NO_WORDS)
                if closing and not intent:
                    self._close(t, "completed")
                elif intent:
                    self._choose(t, intent)
                elif yes and not no:
                    self._enter("menu")
                    self._ask(t, "menu")
                elif no and not yes:
                    self._close(t, "completed")
                else:
                    self._fail(t, "nomatch")
            return
        digit = ev["digit"]
        if self.step == "verify":
            if digit == "*":
                self.buffer = ""
            elif digit in "ABCD":
                self.buffer = ""
                self._fail(t, "nomatch")
                return
            elif digit == "#":
                if len(self.buffer) == 4:
                    self._check_pin(t, self.buffer)
                    return
                self.buffer = ""
                self._fail(t, "nomatch")
                return
            else:
                self.buffer += digit
                if len(self.buffer) == 4:
                    self._check_pin(t, self.buffer)
                    return
            self.timer = (_r(t + self.p["no_input"]), "no_input")
            return
        intent = MENU_KEYS.get(digit)
        if intent:
            self._choose(t, intent)
        else:
            self._fail(t, "nomatch")

    def result(self, parse_errors):
        errors = sorted(parse_errors + self.errors, key=lambda e: e[0])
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
    params = {
        "amd_timeout": float(amd_timeout), "beep_timeout": float(beep_timeout),
        "no_input": float(no_input), "max_retries": int(max_retries),
        "min_conf": float(min_conf), "prompt_len": float(prompt_len),
        "vm_len": float(vm_len), "transfer_timeout": float(transfer_timeout),
        "pin": str(pin), "leave_voicemail": bool(leave_voicemail),
    }
    events, errors = _parse(lines)
    call = _Call(params)
    call.run(events)
    return call.result(errors)


def _fmt_t(t):
    try:
        return "%.3f" % float(t)
    except (TypeError, ValueError):
        return "-"


def summary(result: dict) -> str:
    r = result or {}
    outcome = r.get("outcome") or "-"
    if r.get("transferred_to"):
        outcome = "%s -> %s" % (outcome, r["transferred_to"])
    errors = r.get("errors") or []
    lines = [
        "CALL SUMMARY",
        "outcome: %s" % outcome,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            r.get("amd") or "-", "yes" if r.get("verified") else "no",
            r.get("retries", 0), len(r.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (
            _fmt_t(r["ended_at"]) if r.get("ended_at") is not None else "-",
            r.get("hung_up_by") or "-"),
    ]
    actions = r.get("actions") or []
    width = max([6] + [len(_fmt_t(a.get("t"))) for a in actions])
    lines.append("%*s  %-8s  %s" % (width, "t", "action", "detail"))
    for a in actions:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        lines.append(("%*s  %-8s  %s" % (width, _fmt_t(a.get("t")), do, detail)).rstrip())
    if errors:
        lines.append("errors:")
        for e in errors:
            lines.append("  line %s: %s" % (e[0], e[1]))
    return "\n".join(lines)
