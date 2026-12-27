"""Replay the event log of one phone call handled by a voice agent.

See SPEC.md for the full behaviour. Standard library only.
"""

import json
import math

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
DTMF_KEYS = "0123456789*#"
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")

FILLERS = frozenset(["uh", "um", "hmm", "mhm", "yeah", "ok", "okay", "right"])
DIGIT_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
INTENTS = (
    ("agent", ("agent", "human", "person", "representative", "operator")),
    ("cancel", ("cancel", "close my account", "quit")),
    ("billing", ("bill", "billing", "charge", "payment", "invoice")),
    ("hours", ("hours", "open", "close")),
    ("done", ("no", "bye", "goodbye", "that's all", "nothing")),
)
YES_INTENT = ("yes", ("yes",))
MENU_DTMF = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUES = {"agent": "front_desk", "cancel": "retention", "billing": "billing"}
REPEATABLE = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")
SPEECH_STEPS = ("verify", "menu", "anything_else")


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _norm(text):
    out = []
    for ch in text.lower():
        if ("a" <= ch <= "z") or ("0" <= ch <= "9") or ch == "'":
            out.append(ch)
        else:
            out.append(" ")
    return " ".join("".join(out).split())


def _is_filler(text):
    words = _norm(text).split()
    return all(w in FILLERS for w in words)


def _digits(text):
    result = []
    for word in _norm(text).split():
        if word in DIGIT_WORDS:
            result.append(DIGIT_WORDS[word])
        else:
            for ch in word:
                if "0" <= ch <= "9":
                    result.append(ch)
    return "".join(result)


def _has(normalized, keyword):
    return (" " + keyword + " ") in (" " + normalized + " ")


def _intent(text, allow_yes):
    normalized = _norm(text)
    table = INTENTS + ((YES_INTENT,) if allow_yes else ())
    for name, keywords in table:
        for kw in keywords:
            if _has(normalized, kw):
                return name
    return None


def _validate(obj):
    """Return (code, t, type) where code is None when the event is valid."""
    if not isinstance(obj, dict):
        return "bad_json", None, None
    t = obj.get("t")
    if "t" not in obj or not _is_number(t):
        return "bad_t", None, None
    try:
        tf = float(t)
    except (OverflowError, ValueError, TypeError):
        return "bad_t", None, None
    if not math.isfinite(tf) or tf < 0:
        return "bad_t", None, None
    typ = obj.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return "bad_type", tf, None
    if typ == "amd":
        r = obj.get("result")
        if not isinstance(r, str) or r not in AMD_RESULTS:
            return "bad_field", tf, typ
    elif typ == "user":
        if not isinstance(obj.get("text"), str):
            return "bad_field", tf, typ
        if "conf" in obj:
            c = obj["conf"]
            if not _is_number(c):
                return "bad_field", tf, typ
            try:
                ok = 0 <= c <= 1
            except Exception:
                ok = False
            if not ok:
                return "bad_field", tf, typ
    elif typ == "dtmf":
        d = obj.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_KEYS:
            return "bad_field", tf, typ
    elif typ == "transfer":
        s = obj.get("status")
        if not isinstance(s, str) or s not in TRANSFER_STATUSES:
            return "bad_field", tf, typ
    return None, tf, typ


class _Call(object):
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
        self.pin = pin
        self.leave_voicemail = leave_voicemail

        self.connected = False
        self.over = False
        self.end_seen = False
        self.step = None
        self.last_t = None

        self.timer = None  # (kind, deadline)
        self.playing = None  # [prompt, end]
        self.last_prompt = None
        self.buffer = ""
        self.wrong = 0
        self.misses = 0
        self.verify_input = False
        self.queue = None
        self.fallback_used = False
        self.last_transfer_t = None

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

    # ----- helpers -------------------------------------------------------

    def err(self, n, code):
        self.errors.append((n, code))

    def enter(self, step):
        self.step = step
        self.steps.append(step)
        self.misses = 0

    def finish(self, outcome, ended_at, by):
        self.over = True
        self.outcome = outcome
        self.ended_at = None if ended_at is None else round(ended_at, 3)
        self.hung_up_by = by
        self.timer = None

    def say(self, prompt, t):
        self.actions.append({"t": round(t, 3), "do": "say", "prompt": prompt})
        length = self.vm_len if prompt == "voicemail" else self.prompt_len
        self.playing = [prompt, t + length]
        if self.step in SPEECH_STEPS:
            if prompt in REPEATABLE:
                self.last_prompt = prompt
            self.timer = ("noinput", t + length + self.no_input)

    def say_and_hangup(self, prompt, t, outcome):
        self.say(prompt, t)
        end = t + self.prompt_len
        self.actions.append({"t": round(end, 3), "do": "hangup"})
        self.finish(outcome, end, "agent")

    def speaking(self, t):
        return (self.step in SPEECH_STEPS and self.playing is not None
                and t < self.playing[1])

    def cancel_noinput(self):
        if self.timer is not None and self.timer[0] == "noinput":
            self.timer = None

    # ----- steps ---------------------------------------------------------

    def start_verify(self, t):
        self.enter("verify")
        self.verify_input = False
        self.buffer = ""
        self.say("greet_verify", t)

    def start_voicemail(self, t, beep_heard):
        self.amd = "machine"
        self.playing = None
        if not self.leave_voicemail:
            self.actions.append({"t": round(t, 3), "do": "hangup"})
            self.finish("voicemail_skipped", t, "agent")
            return
        if beep_heard:
            self.leave_message(t)
        else:
            self.enter("vm")
            self.timer = ("beep", t + self.beep_timeout)

    def leave_message(self, t):
        self.say("voicemail", t)
        end = t + self.vm_len
        self.actions.append({"t": round(end, 3), "do": "hangup"})
        self.finish("voicemail_left", end, "agent")

    def transfer_to(self, q, t):
        self.enter("transfer")
        self.say("transfer_notice", t)
        at = t + self.prompt_len
        self.actions.append({"t": round(at, 3), "do": "transfer", "to": q})
        self.queue = q
        self.last_transfer_t = at
        self.timer = ("transfer", at + self.transfer_timeout)

    def transfer_failed(self, t):
        if self.queue != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.queue = "front_desk"
            self.actions.append({"t": round(t, 3), "do": "transfer", "to": "front_desk"})
            self.last_transfer_t = t
            self.timer = ("transfer", t + self.transfer_timeout)
        else:
            self.say_and_hangup("transfer_failed", t, "transfer_failed")

    def miss(self, t):
        self.retries += 1
        self.misses += 1
        if self.misses > self.max_retries:
            self.transfer_to("front_desk", t)
        elif self.step == "verify":
            self.say("retry_verify", t)
        else:
            self.say("retry_menu", t)

    def pin_attempt(self, digits, t):
        self.buffer = ""
        self.misses = 0
        if digits == self.pin:
            self.verified = True
            self.enter("menu")
            self.say("menu", t)
        else:
            self.wrong += 1
            if self.wrong >= 3:
                self.say_and_hangup("goodbye", t, "verify_failed")
            else:
                self.say("retry_verify", t)

    def repeat(self, t):
        prompt = self.last_prompt
        if prompt is None:
            prompt = "greet_verify" if self.step == "verify" else "menu"
        self.say(prompt, t)

    def do_intent(self, intent, t):
        self.misses = 0
        if intent in QUEUES:
            self.transfer_to(QUEUES[intent], t)
        elif intent == "hours":
            if self.step == "menu":
                self.enter("anything_else")
            self.say("hours", t)
        elif intent == "done":
            self.say_and_hangup("goodbye", t, "completed")
        elif intent == "yes":
            self.enter("menu")
            self.say("menu", t)

    # ----- timers --------------------------------------------------------

    def fire_timers(self, t, inclusive):
        while self.timer is not None and not self.over:
            kind, deadline = self.timer
            if deadline < t or (inclusive and deadline <= t):
                self.timer = None
                self.on_timer(kind, deadline)
            else:
                break

    def on_timer(self, kind, d):
        if kind == "amd":
            if self.step == "detect":
                self.amd = "unknown"
                self.start_verify(d)
        elif kind == "beep":
            if self.step == "vm":
                self.leave_message(d)
        elif kind == "noinput":
            if self.step == "verify":
                if self.buffer:
                    self.pin_attempt(self.buffer, d)
                else:
                    self.miss(d)
            elif self.step == "menu":
                self.miss(d)
            elif self.step == "anything_else":
                self.say_and_hangup("goodbye", d, "completed")
        elif kind == "transfer":
            if self.step == "transfer":
                self.transfer_failed(d)

    # ----- events --------------------------------------------------------

    def line(self, n, raw):
        if not isinstance(raw, str):
            if self.over or self.end_seen:
                self.err(n, "after_end")
            else:
                self.err(n, "bad_json")
            return
        s = raw.strip()
        if not s or s.startswith("#"):
            return
        if self.over or self.end_seen:
            self.err(n, "after_end")
            return
        try:
            obj = json.loads(s)
        except Exception:
            self.err(n, "bad_json")
            return
        code, t, typ = _validate(obj)
        if code is not None:
            self.err(n, code)
            return
        if self.last_t is not None and t < self.last_t:
            self.err(n, "out_of_order")
            return
        self.last_t = t

        if typ == "end":
            self.fire_timers(t, True)
            if self.over:
                self.err(n, "after_end")
                return
            self.end_seen = True
            self.end_of_log()
            return

        self.fire_timers(t, False)
        if self.over:
            self.err(n, "after_end")
            return
        self.event(n, typ, t, obj)

    def end_of_log(self):
        if self.over:
            return
        if not self.connected:
            self.finish("no_answer", None, None)
        else:
            self.finish("incomplete", None, None)

    def event(self, n, typ, t, obj):
        if not self.connected:
            if typ == "connect":
                self.connected = True
                self.enter("detect")
                self.timer = ("amd", t + self.amd_timeout)
            elif typ == "hangup":
                self.finish("no_answer", t, "caller")
            else:
                self.err(n, "before_connect")
            return

        if typ == "connect":
            self.err(n, "dup_connect")
            return
        if typ == "hangup":
            outcome = "voicemail_skipped" if self.step == "vm" else "abandoned"
            self.finish(outcome, t, "caller")
            return
        if typ == "transfer":
            if (self.step != "transfer" or self.last_transfer_t is None
                    or t < self.last_transfer_t):
                self.err(n, "stray_transfer")
                return
            status = obj["status"]
            if status == "answered":
                self.transferred_to = self.queue
                self.finish("transferred", t, None)
            else:
                self.timer = None
                self.transfer_failed(t)
            return

        step = self.step
        if step == "detect":
            self.on_detect(typ, t, obj)
        elif step == "vm":
            if typ == "beep":
                self.leave_message(t)
            # user, dtmf, amd ignored
        elif step in SPEECH_STEPS:
            self.on_speech_step(typ, t, obj)
        # step transfer: user, dtmf, beep, amd ignored

    def on_detect(self, typ, t, obj):
        if typ == "amd":
            r = obj["result"]
            if r == "machine":
                self.start_voicemail(t, False)
            else:
                self.amd = r
                self.start_verify(t)
        elif typ == "beep":
            self.start_voicemail(t, True)
        elif typ == "user":
            conf = float(obj.get("conf", 1.0))
            if conf >= self.min_conf:
                self.amd = "human"
                self.start_verify(t)
        elif typ == "dtmf":
            self.amd = "human"
            self.start_verify(t)

    def on_speech_step(self, typ, t, obj):
        if typ == "amd":
            return
        if typ == "beep":
            if (self.step == "verify" and self.amd == "unknown"
                    and not self.verify_input):
                self.start_voicemail(t, True)
            return
        if typ == "user":
            text = obj["text"]
            conf = float(obj.get("conf", 1.0))
            low = conf < self.min_conf
            if self.speaking(t):
                if low or _is_filler(text):
                    return
                self.barge_in(t)
            if self.step == "verify":
                self.verify_input = True
            self.cancel_noinput()
            if self.step == "verify":
                self.buffer = ""
                if low:
                    self.miss(t)
                    return
                digits = _digits(text)
                if len(digits) == 4:
                    self.pin_attempt(digits, t)
                else:
                    self.miss(t)
            else:
                if low:
                    self.miss(t)
                    return
                intent = _intent(text, self.step == "anything_else")
                if intent is None:
                    self.miss(t)
                else:
                    self.do_intent(intent, t)
            return
        if typ == "dtmf":
            key = obj["digit"]
            if self.speaking(t):
                self.barge_in(t)
            if self.step == "verify":
                self.verify_input = True
            self.cancel_noinput()
            if key == "*":
                self.repeat(t)
                return
            if self.step == "verify":
                if key == "#":
                    self.pin_attempt(self.buffer, t)
                else:
                    self.buffer += key
                    if len(self.buffer) >= 4:
                        self.pin_attempt(self.buffer, t)
                    else:
                        self.timer = ("noinput", t + self.no_input)
            else:
                intent = MENU_DTMF.get(key)
                if intent is None:
                    self.miss(t)
                else:
                    self.do_intent(intent, t)

    def barge_in(self, t):
        self.interrupts.append({"t": round(t, 3), "prompt": self.playing[0]})
        self.playing[1] = t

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
             min_conf=0.6, prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True):
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    try:
        items = list(lines)
    except Exception:
        items = []
    for n, raw in enumerate(items, 1):
        try:
            call.line(n, raw)
        except Exception:
            # A3: never raise. Treat an unexpected failure as a malformed line.
            call.err(n, "bad_json")
    if not call.over:
        call.end_of_log()
    return call.result()


def summary(result):
    outcome = result.get("outcome")
    to = result.get("transferred_to")
    line2 = "outcome: %s" % outcome
    if to is not None:
        line2 += " -> %s" % to
    amd = result.get("amd")
    errors = result.get("errors") or []
    lines = [
        "CALL SUMMARY",
        line2,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            amd if amd is not None else "-",
            "yes" if result.get("verified") else "no",
            result.get("retries", 0),
            len(result.get("interrupts") or []),
            len(errors),
        ),
        "ended: %s  by: %s" % (
            "%.3f" % result["ended_at"] if result.get("ended_at") is not None else "-",
            result.get("hung_up_by") if result.get("hung_up_by") is not None else "-",
        ),
        "%6s  %-8s  %s" % ("t", "action", "detail"),
    ]
    for a in result.get("actions") or []:
        do = a.get("do")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        lines.append(f"{a['t']:6.3f}  {do:<8s}  {detail}")
    if errors:
        lines.append("errors:")
        for n, code in errors:
            lines.append("  line %s: %s" % (n, code))
    return "\n".join(l.rstrip() for l in lines)
