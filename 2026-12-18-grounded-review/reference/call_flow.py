"""Reference implementation of specs/call_flow.md (hidden from builders)."""
import json
import math
import re

TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
TRANSFER_STATUS = {"answered", "busy", "no_answer", "failed"}
DIGITS = set("0123456789*#")
FILLERS = {"uh", "um", "hmm", "mhm", "yeah", "ok", "okay", "right"}
NUMBER_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
                "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
INTENTS = [
    ("agent", ["agent", "human", "person", "representative", "operator"]),
    ("cancel", ["cancel", "close my account", "quit"]),
    ("billing", ["bill", "billing", "charge", "payment", "invoice"]),
    ("hours", ["hours", "open", "close"]),
    ("done", ["no", "bye", "goodbye", "that's all", "nothing"]),
]
DTMF_INTENT = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUE = {"agent": "front_desk", "cancel": "retention", "billing": "billing"}


def _norm(text):
    s = re.sub(r"[^a-z0-9' ]", " ", text.lower())
    return " ".join(s.split())


def _intent(text, allow_yes):
    padded = " " + _norm(text) + " "
    for name, kws in INTENTS:
        if any(" " + k + " " in padded for k in kws):
            return name
    if allow_yes and " yes " in padded:
        return "yes"
    return None


def _digits(text):
    out = []
    for m in re.finditer(r"[0-9]|[a-z]+", text.lower()):
        tok = m.group(0)
        if tok.isdigit():
            out.append(tok)
        elif tok in NUMBER_WORDS:
            out.append(NUMBER_WORDS[tok])
    return "".join(out)


def _is_filler(text):
    words = _norm(text).split()
    return all(w in FILLERS for w in words)


def _num(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(float(x))
    except OverflowError:
        return False


def _r(x):
    return round(x, 3)


def _validate(ev):
    """Return an error code, or None if the event is well formed."""
    t = ev.get("t")
    if not _num(t) or t < 0:
        return "bad_t"
    typ = ev.get("type")
    if typ not in TYPES:
        return "bad_type"
    if typ == "amd" and ev.get("result") not in AMD_RESULTS:
        return "bad_field"
    if typ == "user":
        if not isinstance(ev.get("text"), str):
            return "bad_field"
        if "conf" in ev and (not _num(ev["conf"]) or not 0 <= ev["conf"] <= 1):
            return "bad_field"
    if typ == "dtmf":
        d = ev.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DIGITS:
            return "bad_field"
    if typ == "transfer" and ev.get("status") not in TRANSFER_STATUS:
        return "bad_field"
    return None


class Call:
    def __init__(self, s):
        self.s = s
        self.step = None          # None until connect
        self.over = False
        self.ended = False        # an `end` event was seen
        self.res = {"outcome": None, "ended_at": None, "hung_up_by": None, "amd": None,
                    "verified": False, "transferred_to": None, "steps": [], "actions": [],
                    "interrupts": [], "retries": 0, "errors": []}
        self.timer = None         # (deadline, kind)
        self.speech_end = 0.0
        self.prompt = None
        self.last_prompt = None
        self.miss = 0
        self.pin_fails = 0
        self.buffer = ""
        self.any_input = False
        self.pending = None
        self.transfer_at = None
        self.fallback = False

    # -- helpers
    def act(self, t, do, **kw):
        a = {"t": _r(t), "do": do}
        a.update(kw)
        self.res["actions"].append(a)

    def enter(self, step):
        self.step = step
        self.res["steps"].append(step)
        self.miss = 0

    def say(self, t, prompt, length=None):
        length = self.s["prompt_len"] if length is None else length
        self.act(t, "say", prompt=prompt)
        self.prompt = prompt
        if prompt not in ("transfer_notice", "transfer_failed", "goodbye", "voicemail"):
            self.last_prompt = prompt
        self.speech_end = t + length
        if self.step in ("verify", "menu", "anything_else"):
            self.timer = (self.speech_end + self.s["no_input"], "no_input")

    def finish(self, outcome, ended_at, by):
        self.over = True
        self.timer = None
        self.res["outcome"] = outcome
        self.res["ended_at"] = None if ended_at is None else _r(ended_at)
        self.res["hung_up_by"] = by

    def agent_hangup(self, t, prompt, outcome, length=None):
        length = self.s["prompt_len"] if length is None else length
        if prompt:
            self.act(t, "say", prompt=prompt)
            t = t + length
        self.act(t, "hangup")
        self.finish(outcome, t, "agent")

    # -- flow
    def start_verify(self, t):
        self.enter("verify")
        self.say(t, "greet_verify")

    def enter_vm(self, t, beep_heard):
        self.res["amd"] = "machine"
        if not self.s["leave_voicemail"]:
            self.agent_hangup(t, None, "voicemail_skipped")
            return
        if beep_heard:
            self.leave_vm(t)
        else:
            self.enter("vm")
            self.timer = (t + self.s["beep_timeout"], "beep")

    def leave_vm(self, t):
        self.agent_hangup(t, "voicemail", "voicemail_left", length=self.s["vm_len"])

    def start_transfer(self, t, to):
        self.enter("transfer")
        self.say(t, "transfer_notice")
        self.transfer_at = t + self.s["prompt_len"]
        self.act(self.transfer_at, "transfer", to=to)
        self.pending = to
        self.timer = (self.transfer_at + self.s["transfer_timeout"], "transfer")

    def transfer_result(self, t, status):
        if status == "answered":
            self.res["transferred_to"] = self.pending
            self.finish("transferred", t, None)
            return
        if self.pending != "front_desk" and not self.fallback:
            self.fallback = True
            self.pending = "front_desk"
            self.act(t, "transfer", to="front_desk")
            self.transfer_at = t
            self.timer = (t + self.s["transfer_timeout"], "transfer")
        else:
            self.agent_hangup(t, "transfer_failed", "transfer_failed")

    def miss_input(self, t):
        self.res["retries"] += 1
        self.miss += 1
        if self.miss > self.s["max_retries"]:
            self.start_transfer(t, "front_desk")
        else:
            self.say(t, "retry_verify" if self.step == "verify" else "retry_menu")

    def pin_attempt(self, t, digits):
        self.buffer = ""
        self.miss = 0
        if digits == self.s["pin"]:
            self.res["verified"] = True
            self.enter("menu")
            self.say(t, "menu")
            return
        self.pin_fails += 1
        if self.pin_fails >= 3:
            self.agent_hangup(t, "goodbye", "verify_failed")
        else:
            self.say(t, "retry_verify")

    def do_intent(self, t, intent):
        self.miss = 0
        if intent in QUEUE:
            self.start_transfer(t, QUEUE[intent])
        elif intent == "hours":
            if self.step != "anything_else":
                self.enter("anything_else")
            self.say(t, "hours")
        elif intent == "done":
            self.agent_hangup(t, "goodbye", "completed")
        elif intent == "yes":
            self.enter("menu")
            self.say(t, "menu")

    def fire(self, deadline, kind):
        self.timer = None
        if kind == "amd":
            self.res["amd"] = "unknown"
            self.start_verify(deadline)
        elif kind == "beep":
            self.leave_vm(deadline)
        elif kind == "transfer":
            self.transfer_result(deadline, "no_answer")
        elif kind == "no_input":
            if self.step == "anything_else":
                self.agent_hangup(deadline, "goodbye", "completed")
            elif self.step == "verify" and self.buffer:
                self.pin_attempt(deadline, self.buffer)
            else:
                self.miss_input(deadline)

    def run_timers(self, t, inclusive):
        while self.timer and not self.over and (self.timer[0] <= t if inclusive else self.timer[0] < t):
            self.fire(*self.timer)

    def speaking(self, t):
        return self.step in ("verify", "menu", "anything_else") and t < self.speech_end

    def barge(self, t):
        if self.speaking(t):
            self.res["interrupts"].append({"t": _r(t), "prompt": self.prompt})
            self.speech_end = t
        self.timer = None

    def event(self, ev, line_no):
        t, typ = ev["t"], ev["type"]
        if typ == "end":
            self.run_timers(t, inclusive=True)
            self.ended = True
            if not self.over:
                self.finish("no_answer" if self.step is None else "incomplete", None, None)
            return
        if self.step is None:
            if typ == "connect":
                self.enter("detect")
                self.timer = (t + self.s["amd_timeout"], "amd")
            elif typ == "hangup":
                self.finish("no_answer", t, "caller")
            else:
                self.res["errors"].append((line_no, "before_connect"))
            return
        self.run_timers(t, inclusive=False)
        if self.over:
            self.res["errors"].append((line_no, "after_end"))
            return
        if typ == "connect":
            self.res["errors"].append((line_no, "dup_connect"))
            return
        if typ == "hangup":
            self.finish("voicemail_skipped" if self.step == "vm" else "abandoned", t, "caller")
            return
        if typ == "transfer":
            if self.step == "transfer" and self.transfer_at is not None and t >= self.transfer_at:
                self.transfer_result(t, ev["status"])
            else:
                self.res["errors"].append((line_no, "stray_transfer"))
            return
        conf = ev.get("conf", 1.0)
        if self.step == "detect":
            if typ == "amd":
                self.timer = None
                if ev["result"] == "machine":
                    self.enter_vm(t, beep_heard=False)
                else:
                    self.res["amd"] = ev["result"]
                    self.start_verify(t)
            elif typ == "beep":
                self.timer = None
                self.enter_vm(t, beep_heard=True)
            elif typ == "dtmf" or (typ == "user" and conf >= self.s["min_conf"]):
                self.timer = None
                self.res["amd"] = "human"
                self.start_verify(t)
            return
        if self.step == "vm":
            if typ == "beep":
                self.timer = None
                self.leave_vm(t)
            return
        if self.step == "transfer":
            return
        # verify, menu, anything_else
        if typ == "amd":
            return
        if typ == "beep":
            if self.step == "verify" and self.res["amd"] == "unknown" and not self.any_input:
                self.timer = None
                self.enter_vm(t, beep_heard=True)
            return
        if typ == "user":
            if self.speaking(t) and (conf < self.s["min_conf"] or _is_filler(ev["text"])):
                return
            self.any_input = True
            self.barge(t)
            if conf < self.s["min_conf"]:
                self.miss_input(t)
                return
            if self.step == "verify":
                self.buffer = ""
                d = _digits(ev["text"])
                if len(d) == 4:
                    self.pin_attempt(t, d)
                else:
                    self.miss_input(t)
            else:
                intent = _intent(ev["text"], allow_yes=self.step == "anything_else")
                if intent:
                    self.do_intent(t, intent)
                else:
                    self.miss_input(t)
            return
        if typ == "dtmf":
            d = ev["digit"]
            self.any_input = True
            self.barge(t)
            if d == "*":
                self.say(t, self.last_prompt)
                return
            if self.step == "verify":
                if d == "#":
                    self.pin_attempt(t, self.buffer)
                else:
                    self.buffer += d
                    if len(self.buffer) == 4:
                        self.pin_attempt(t, self.buffer)
                    else:
                        self.timer = (t + self.s["no_input"], "no_input")
            else:
                intent = DTMF_INTENT.get(d)
                if intent:
                    self.do_intent(t, intent)
                else:
                    self.miss_input(t)


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234", leave_voicemail=True):
    s = dict(amd_timeout=amd_timeout, beep_timeout=beep_timeout, no_input=no_input,
             max_retries=max_retries, min_conf=min_conf, prompt_len=prompt_len, vm_len=vm_len,
             transfer_timeout=transfer_timeout, pin=pin, leave_voicemail=leave_voicemail)
    c = Call(s)
    last_t = None
    for i, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if c.over or c.ended:
            c.res["errors"].append((i, "after_end"))
            continue
        try:
            ev = json.loads(line)
        except (ValueError, RecursionError):
            c.res["errors"].append((i, "bad_json"))
            continue
        if not isinstance(ev, dict):
            c.res["errors"].append((i, "bad_json"))
            continue
        code = _validate(ev)
        if code:
            c.res["errors"].append((i, code))
            continue
        if last_t is not None and ev["t"] < last_t:
            c.res["errors"].append((i, "out_of_order"))
            continue
        last_t = ev["t"]
        c.event(ev, i)
    if not c.over and not c.ended:
        c.finish("no_answer" if c.step is None else "incomplete", None, None)
    return c.res


def _f(x):
    return "-" if x is None else f"{x:.3f}"


def summary(result):
    r = result
    head = f"outcome: {r['outcome']}"
    if r.get("transferred_to"):
        head += f" -> {r['transferred_to']}"
    out = ["CALL SUMMARY", head,
           f"amd: {r['amd'] or '-'}  verified: {'yes' if r['verified'] else 'no'}  retries: {r['retries']}"
           f"  interrupts: {len(r['interrupts'])}  errors: {len(r['errors'])}",
           f"ended: {_f(r['ended_at'])}  by: {r['hung_up_by'] or '-'}",
           "     t  action    detail"]
    for a in r["actions"]:
        detail = a.get("prompt") or a.get("to") or ""
        out.append(f"{a['t']:6.3f}  {a['do']:<8s}  {detail}".rstrip())
    if r["errors"]:
        out.append("errors:")
        for ln, code in r["errors"]:
            out.append(f"  line {ln}: {code}")
    return "\n".join(out)
