"""Replay the event log of one voice-agent phone call (see SPEC.md)."""

import json
import math
import re

EVENT_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
DTMF_KEYS = set("0123456789*#")
TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}

FILLERS = {"uh", "um", "hmm", "mhm", "yeah", "ok", "okay", "right"}
NUM_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
INTENTS = [
    ("agent", ["agent", "human", "person", "representative", "operator"]),
    ("cancel", ["cancel", "close my account", "quit"]),
    ("billing", ["bill", "billing", "charge", "payment", "invoice"]),
    ("hours", ["hours", "open", "close"]),
    ("done", ["no", "bye", "goodbye", "that's all", "nothing"]),
]
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
INTENT_QUEUES = {"agent": "front_desk", "cancel": "retention", "billing": "billing"}
REPEATABLE = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}
SPEECH_STEPS = {"verify", "menu", "anything_else"}

# Tolerance when comparing an event time with a computed time (deadline, prompt end,
# transfer action), so that decimal times that are "exactly equal" compare equal.
EPS = 1e-9


def _r(x):
    return round(float(x), 3)


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _normalize(text):
    chars = []
    for c in text.lower():
        if ("a" <= c <= "z") or ("0" <= c <= "9") or c == "'" or c == " ":
            chars.append(c)
        else:
            chars.append(" ")
    return " ".join("".join(chars).split())


def _is_filler(text):
    words = _normalize(text).split()
    return all(w in FILLERS for w in words)


def _digits(text):
    out = []
    for tok in re.findall(r"[a-z]+|[0-9]", text.lower()):
        if tok in NUM_WORDS:
            out.append(NUM_WORDS[tok])
        elif len(tok) == 1 and "0" <= tok <= "9":
            out.append(tok)
    return "".join(out)


def _has(norm, phrase):
    return (" " + phrase + " ") in (" " + norm + " ")


def _intent(text, with_yes):
    norm = _normalize(text)
    for name, words in INTENTS:
        if any(_has(norm, w) for w in words):
            return name
    if with_yes and _has(norm, "yes"):
        return "yes"
    return None


def _validate(obj):
    """Return (code, t) where code is None when the event is valid."""
    if not isinstance(obj, dict):
        return "bad_json", None
    if "t" not in obj or not _is_number(obj["t"]):
        return "bad_t", None
    try:
        t = float(obj["t"])
    except (OverflowError, ValueError, TypeError):
        return "bad_t", None
    if not math.isfinite(t) or t < 0:
        return "bad_t", None
    etype = obj.get("type")
    if not isinstance(etype, str) or etype not in EVENT_TYPES:
        return "bad_type", t
    if etype == "amd":
        r = obj.get("result")
        if not isinstance(r, str) or r not in AMD_RESULTS:
            return "bad_field", t
    elif etype == "user":
        if not isinstance(obj.get("text"), str):
            return "bad_field", t
        if "conf" in obj:
            c = obj["conf"]
            if not _is_number(c):
                return "bad_field", t
            try:
                ok = 0 <= c <= 1
            except Exception:
                ok = False
            if not ok:
                return "bad_field", t
    elif etype == "dtmf":
        d = obj.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_KEYS:
            return "bad_field", t
    elif etype == "transfer":
        s = obj.get("status")
        if not isinstance(s, str) or s not in TRANSFER_STATUSES:
            return "bad_field", t
    return None, t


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
        self.pin = pin if isinstance(pin, str) else str(pin)
        self.leave_voicemail = leave_voicemail

        self.connected = False
        self.over = False
        self.ended_seen = False
        self.step = None
        self.timer = None  # (kind, deadline)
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

        self.cur_prompt = None
        self.cur_end = None
        self.last_prompt = None
        self.buffer = ""
        self.wrong = 0
        self.step_miss = 0
        self.input_in_verify = False
        self.queue = None
        self.fallback_used = False
        self.last_transfer_t = None

    # ----- lines -----------------------------------------------------------
    def feed(self, idx, raw):
        if isinstance(raw, str):
            s = raw.strip()
            if not s or s.startswith("#"):
                return
        if self.over or self.ended_seen:
            self.errors.append((idx, "after_end"))
            return
        if not isinstance(raw, str):
            self.errors.append((idx, "bad_json"))
            return
        try:
            obj = json.loads(s)
        except Exception:
            self.errors.append((idx, "bad_json"))
            return
        code, t = _validate(obj)
        if code is None and self.last_t is not None and t < self.last_t:
            code = "out_of_order"
        if code is not None:
            self.errors.append((idx, code))
            return
        self.last_t = t
        self.handle(idx, obj, t)

    # ----- helpers ---------------------------------------------------------
    def enter(self, step):
        self.step = step
        self.steps.append(step)
        self.step_miss = 0

    def say(self, prompt, t):
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        dur = self.vm_len if prompt == "voicemail" else self.prompt_len
        self.cur_prompt = prompt
        self.cur_end = t + dur
        if prompt in REPEATABLE:
            self.last_prompt = prompt
            self.timer = ("no_input", t + self.prompt_len + self.no_input)

    def finish(self, outcome, ended_at, by):
        self.over = True
        self.outcome = outcome
        self.ended_at = None if ended_at is None else _r(ended_at)
        self.hung_up_by = by
        self.timer = None

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(outcome, t, "agent")

    def say_then_hangup(self, prompt, t, outcome):
        self.say(prompt, t)
        self.agent_hangup(t + self.prompt_len, outcome)

    def speaking(self, t):
        return (self.step in SPEECH_STEPS and self.cur_end is not None
                and t < self.cur_end - EPS)

    # ----- timers ----------------------------------------------------------
    def fire(self, t, inclusive):
        while self.timer is not None and not self.over:
            kind, dl = self.timer
            due = dl <= t + EPS if inclusive else dl < t - EPS
            if not due:
                break
            self.timer = None
            self.on_timer(kind, dl)

    def on_timer(self, kind, dl):
        if kind == "amd":
            self.amd = "unknown"
            self.start_verify(dl)
        elif kind == "beep":
            self.leave_message(dl)
        elif kind == "transfer":
            self.transfer_fail(dl)
        elif kind == "no_input":
            if self.step == "verify" and self.buffer:
                self.pin_attempt(self.buffer, dl)
            elif self.step == "anything_else":
                self.say_then_hangup("goodbye", dl, "completed")
            else:
                self.miss(dl)

    # ----- flow ------------------------------------------------------------
    def start_verify(self, t):
        self.enter("verify")
        self.say("greet_verify", t)

    def start_voicemail(self, t, heard):
        self.amd = "machine"
        if not self.leave_voicemail:
            self.agent_hangup(t, "voicemail_skipped")
        elif heard:
            self.leave_message(t)
        else:
            self.enter("vm")
            self.timer = ("beep", t + self.beep_timeout)

    def leave_message(self, t):
        self.say("voicemail", t)
        self.agent_hangup(t + self.vm_len, "voicemail_left")

    def miss(self, t):
        self.retries += 1
        self.step_miss += 1
        if self.step_miss > self.max_retries:
            self.transfer_to("front_desk", t)
        elif self.step == "verify":
            self.say("retry_verify", t)
        else:
            self.say("retry_menu", t)

    def repeat(self, t):
        if self.last_prompt is not None:
            self.say(self.last_prompt, t)

    def pin_attempt(self, digits, t):
        self.buffer = ""
        self.step_miss = 0
        if digits == self.pin:
            self.verified = True
            self.enter("menu")
            self.say("menu", t)
        else:
            self.wrong += 1
            if self.wrong >= 3:
                self.say_then_hangup("goodbye", t, "verify_failed")
            else:
                self.say("retry_verify", t)

    def transfer_to(self, queue, t):
        self.enter("transfer")
        self.say("transfer_notice", t)
        at = t + self.prompt_len
        self.actions.append({"t": _r(at), "do": "transfer", "to": queue})
        self.queue = queue
        self.last_transfer_t = at
        self.timer = ("transfer", at + self.transfer_timeout)

    def transfer_fail(self, t):
        if self.queue != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.queue = "front_desk"
            self.actions.append({"t": _r(t), "do": "transfer", "to": "front_desk"})
            self.last_transfer_t = t
            self.timer = ("transfer", t + self.transfer_timeout)
        else:
            self.transferred_to = None
            self.say_then_hangup("transfer_failed", t, "transfer_failed")

    def do_intent(self, intent, t):
        self.step_miss = 0
        if intent in INTENT_QUEUES:
            self.transfer_to(INTENT_QUEUES[intent], t)
        elif intent == "hours":
            if self.step == "menu":
                self.enter("anything_else")
            self.say("hours", t)
        elif intent == "done":
            self.say_then_hangup("goodbye", t, "completed")
        elif intent == "yes":
            self.enter("menu")
            self.say("menu", t)

    # ----- events ----------------------------------------------------------
    def handle(self, idx, ev, t):
        etype = ev["type"]
        if etype == "end":
            self.fire(t, inclusive=True)
            self.ended_seen = True
            return
        self.fire(t, inclusive=False)
        if self.over:
            self.errors.append((idx, "after_end"))
            return
        if not self.connected:
            if etype == "connect":
                self.connected = True
                self.enter("detect")
                self.timer = ("amd", t + self.amd_timeout)
            elif etype == "hangup":
                self.finish("no_answer", t, "caller")
            else:
                self.errors.append((idx, "before_connect"))
            return
        if etype == "connect":
            self.errors.append((idx, "dup_connect"))
        elif etype == "hangup":
            outcome = "voicemail_skipped" if self.step == "vm" else "abandoned"
            self.finish(outcome, t, "caller")
        elif etype == "transfer":
            if (self.step != "transfer" or self.last_transfer_t is None
                    or t < self.last_transfer_t - EPS):
                self.errors.append((idx, "stray_transfer"))
            elif ev["status"] == "answered":
                self.transferred_to = self.queue
                self.finish("transferred", t, None)
            else:
                self.transfer_fail(t)
        elif etype == "amd":
            if self.step == "detect":
                if ev["result"] == "machine":
                    self.start_voicemail(t, heard=False)
                else:
                    self.amd = ev["result"]
                    self.start_verify(t)
        elif etype == "beep":
            if self.step == "detect":
                self.start_voicemail(t, heard=True)
            elif self.step == "vm":
                self.leave_message(t)
            elif (self.step == "verify" and self.amd == "unknown"
                  and not self.input_in_verify):
                self.start_voicemail(t, heard=True)
        elif etype in ("user", "dtmf"):
            conf = float(ev.get("conf", 1.0)) if etype == "user" else 1.0
            if self.step == "detect":
                if etype == "dtmf" or conf >= self.min_conf:
                    self.amd = "human"
                    self.start_verify(t)
            elif self.step in SPEECH_STEPS:
                self.speech_input(etype, ev, conf, t)
            # vm, transfer: ignored

    def speech_input(self, etype, ev, conf, t):
        if self.speaking(t):
            if etype == "user" and (conf < self.min_conf or _is_filler(ev["text"])):
                return
            self.interrupts.append({"t": _r(t), "prompt": self.cur_prompt})
            self.cur_end = t
        if self.timer is not None and self.timer[0] == "no_input":
            self.timer = None
        if self.step == "verify":
            self.input_in_verify = True
            self.verify_input(etype, ev, conf, t)
        else:
            self.menu_input(etype, ev, conf, t)

    def verify_input(self, etype, ev, conf, t):
        if etype == "user":
            self.buffer = ""
            if conf < self.min_conf:
                self.miss(t)
                return
            digits = _digits(ev["text"])
            if len(digits) == 4:
                self.pin_attempt(digits, t)
            else:
                self.miss(t)
            return
        d = ev["digit"]
        if d == "*":
            self.repeat(t)
        elif d == "#":
            self.pin_attempt(self.buffer, t)
        else:
            self.buffer += d
            if len(self.buffer) >= 4:
                self.pin_attempt(self.buffer, t)
            else:
                self.timer = ("no_input", t + self.no_input)

    def menu_input(self, etype, ev, conf, t):
        if etype == "user":
            if conf < self.min_conf:
                self.miss(t)
                return
            intent = _intent(ev["text"], self.step == "anything_else")
            if intent is None:
                self.miss(t)
            else:
                self.do_intent(intent, t)
            return
        d = ev["digit"]
        if d == "*":
            self.repeat(t)
        elif d in MENU_KEYS:
            self.do_intent(MENU_KEYS[d], t)
        else:
            self.miss(t)

    def result(self):
        if not self.over:
            outcome = "incomplete" if self.connected else "no_answer"
            ended_at, by = None, None
        else:
            outcome, ended_at, by = self.outcome, self.ended_at, self.hung_up_by
        return {
            "outcome": outcome,
            "ended_at": ended_at,
            "hung_up_by": by,
            "amd": self.amd,
            "verified": bool(self.verified),
            "transferred_to": self.transferred_to,
            "steps": list(self.steps),
            "actions": list(self.actions),
            "interrupts": list(self.interrupts),
            "retries": int(self.retries),
            "errors": list(self.errors),
        }


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2,
             min_conf=0.6, prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True):
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf, prompt_len,
                 vm_len, transfer_timeout, pin, leave_voicemail)
    try:
        for idx, raw in enumerate(lines, 1):
            try:
                call.feed(idx, raw)
            except Exception:  # defensive: A3, never raise
                pass
    except Exception:
        pass
    try:
        return call.result()
    except Exception:
        return {
            "outcome": "incomplete", "ended_at": None, "hung_up_by": None, "amd": None,
            "verified": False, "transferred_to": None, "steps": [], "actions": [],
            "interrupts": [], "retries": 0, "errors": [],
        }


def summary(result):
    def dash(v):
        return "-" if v is None else str(v)

    outcome = str(result.get("outcome"))
    if result.get("transferred_to") is not None:
        outcome += " -> " + str(result["transferred_to"])
    ended = result.get("ended_at")
    ended_s = "-" if ended is None else "%.3f" % ended
    errors = result.get("errors") or []
    lines = [
        "CALL SUMMARY",
        "outcome: " + outcome,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            dash(result.get("amd")), "yes" if result.get("verified") else "no",
            result.get("retries", 0), len(result.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (ended_s, dash(result.get("hung_up_by"))),
        "     t  action    detail",
    ]
    for a in result.get("actions") or []:
        do = a.get("do", "")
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
            lines.append(f"  line {n}: {code}")
    return "\n".join(line.rstrip() for line in lines)
