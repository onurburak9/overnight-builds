"""Replay one outbound voice-agent call from its JSON Lines event log.

`run_call(lines, ...)` simulates the agent against the logged events and returns what it did and
how the call ended; `summary(result)` renders that as text.

Decisions the brief leaves open (kept deliberately simple and consistent):

* Timers (AMD wait, beep wait, end of a prompt, silence, transfer wait) fire only when the clock
  passes them: an event stamped exactly at a deadline is handled before the timer ("up to").
  The `end` event is not content, so timers due at or before it fire first.
* AMD `unknown`, or no AMD result in time, is treated as a person (amd = "unknown"). Real speech
  or a key press before the AMD result means a person (amd = "human"); fillers and low-confidence
  speech before AMD are ignored (they may be a machine's greeting). PIN digits in those first words
  or keys count towards the PIN; other first words ("hello?") are just a greeting.
* No beep within `beep_timeout`: the voicemail is left anyway.
* "uh"/"ok"-style fillers are ignored everywhere. Low-confidence speech is ignored while a prompt
  plays and counts as "no match" afterwards. Keys always barge in.
* PIN digits, spoken or keyed, collect across utterances/keys until there are as many as the PIN
  has; then they are checked. Silence or `#` after a partial PIN checks it (a wrong PIN). Wrong
  PINs have their own counter (three end the call); silence / no match use the retry counter of
  the step (`verify` or `menu`), `retries` in the result counts those re-prompts.
* In the menu an utterance that is only a key number ("one", "press 0") acts like that key.
* After `hours`, the step is `anything_else`: an option starts it, "no" says goodbye, "yes" plays
  the menu again, silence or anything else re-prompts the menu (`retry_menu`).
* A failed transfer (busy / no_answer / failed / no answer within `transfer_timeout`) tries
  `front_desk` once more, straight away (also when the failed queue was `front_desk`); if that
  fails too the agent says `transfer_failed` and hangs up.
* A caller hang-up while the agent says goodbye / transfer_failed keeps that outcome; any other
  caller hang-up after connect is `abandoned`. No connect at all is `no_answer`; a log that stops
  before the call ends is `incomplete` (ended_at = time of the last event / `end`).
"""

import json
import math
import re

EVENT_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}
DTMF_KEYS = set("0123456789*#")

INTERRUPTIBLE = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}

FILLERS = {"uh", "um", "umm", "uhh", "uhm", "er", "erm", "ah", "hmm", "hm", "mm", "mhm",
           "ok", "okay", "uh-huh"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please"}
NO_WORDS = {"no", "nope", "nothing", "nah", "done", "bye", "goodbye"}
INTENT_WORDS = {
    "billing": {"billing", "bill", "bills"},
    "cancel": {"cancel", "cancellation", "cancelling", "canceling"},
    "hours": {"hours", "hour"},
    "agent": {"agent", "representative", "operator", "human", "person"},
}
INTENT_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
INTENT_QUEUE = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
DIGIT_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
               "six": "6", "seven": "7", "eight": "8", "nine": "9"}
KEY_WORDS = {"press", "key", "option", "number"}
MAX_WRONG_PINS = 3

_TOKEN = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")


def _r(x):
    """Round computed times so 0.1 + 0.2 style noise never shows up or decides a race."""
    return round(float(x), 9)


def _tokens(text):
    return _TOKEN.findall(text.lower())


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _finite_number(x):
    """A real number that fits a float (huge JSON integers overflow and do not count)."""
    if not _is_number(x):
        return False
    try:
        return math.isfinite(float(x))
    except (OverflowError, ValueError):
        return False


def _digits(toks):
    return "".join(DIGIT_WORDS.get(tok, tok if tok.isdigit() else "") for tok in toks)


def _param(name, value, kind=float):
    """Check a run_call parameter: a bad one is the caller's bug, not a bad log line."""
    if isinstance(value, bool) or not _finite_number(value) or value < 0:
        raise ValueError("%s must be a non-negative number, got %r" % (name, value))
    if kind is int:
        if value != int(value):
            raise ValueError("%s must be a whole number, got %r" % (name, value))
        return int(value)
    return float(value)


def _parse(raw):
    """Return (event, None) or (None, error_code); (None, None) means skip the line."""
    if isinstance(raw, bytes):
        try:
            raw = raw.decode("utf-8")
        except Exception:
            return None, "bad_json"
    if not isinstance(raw, str):
        return None, "bad_json"
    s = raw.strip()
    if not s or s.startswith("#"):
        return None, None
    try:
        ev = json.loads(s)
    except Exception:
        return None, "bad_json"
    if not isinstance(ev, dict):
        return None, "bad_json"
    t = ev.get("t")
    if not _finite_number(t) or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return None, "bad_type"
    out = {"t": float(t), "type": typ}
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS:
            return None, "bad_field"
        out["result"] = ev["result"]
    elif typ == "user":
        text = ev.get("text")
        if not isinstance(text, str):
            return None, "bad_field"
        conf = ev.get("conf")
        if conf is not None:
            if not _finite_number(conf) or conf < 0 or conf > 1:
                return None, "bad_field"
        out["text"] = text
        out["conf"] = 1.0 if conf is None else float(conf)
    elif typ == "dtmf":
        d = ev.get("digit")
        if _is_number(d) and d == int(d) and 0 <= d <= 9:
            d = str(int(d))
        if not isinstance(d, str) or d not in DTMF_KEYS:
            return None, "bad_field"
        out["digit"] = d
    elif typ == "transfer":
        if ev.get("status") not in TRANSFER_STATUSES:
            return None, "bad_field"
        out["status"] = ev["status"]
    return out, None


class _Call:
    def __init__(self, amd_timeout, beep_timeout, no_input, max_retries, min_conf, prompt_len,
                 vm_len, transfer_timeout, pin, leave_voicemail):
        self.amd_timeout = _param("amd_timeout", amd_timeout)
        self.beep_timeout = _param("beep_timeout", beep_timeout)
        self.no_input = _param("no_input", no_input)
        self.max_retries = _param("max_retries", max_retries, int)
        self.min_conf = _param("min_conf", min_conf)
        self.prompt_len = _param("prompt_len", prompt_len)
        self.vm_len = _param("vm_len", vm_len)
        self.transfer_timeout = _param("transfer_timeout", transfer_timeout)
        if pin is None or isinstance(pin, bool):
            raise ValueError("pin must be given, got %r" % (pin,))
        self.pin = str(pin)
        if not self.pin:
            raise ValueError("pin must not be empty")
        self.leave_voicemail = bool(leave_voicemail)

        self.phase = None          # None = before connect
        self.connected = False
        self.timer = None          # (deadline, kind, data)
        self.prompt = None
        self.prompt_end = None
        self.pending_outcome = None
        self.queue = None
        self.fallback_used = False
        self.buffer = ""
        self.wrong_pins = 0
        self.counters = {"verify": 0, "menu": 0}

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

    # ---- primitives -------------------------------------------------------------------------
    def step(self, name):
        if not self.steps or self.steps[-1] != name:
            self.steps.append(name)

    def say(self, t, prompt):
        t = _r(t)
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = _r(t + (self.vm_len if prompt == "voicemail" else self.prompt_len))
        if prompt in INTERRUPTIBLE:
            self.timer = (_r(self.prompt_end + self.no_input), "no_input", None)
        else:
            self.timer = None

    def playing(self, t):
        return (self.prompt in INTERRUPTIBLE and self.prompt_end is not None
                and t < self.prompt_end)

    def finish(self, outcome, t, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.phase = "done"
        self.timer = None

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(outcome, t, "agent")

    # ---- flow pieces ------------------------------------------------------------------------
    def greet(self, t):
        self.phase = "verify"
        self.step("verify")
        self.say(t, "greet_verify")

    def enter_menu(self, t, prompt="menu"):
        self.phase = "menu"
        self.step("menu")
        self.say(t, prompt)

    def start_transfer(self, t, queue):
        self.phase = "notice"
        self.step("transfer")
        self.say(t, "transfer_notice")
        self.timer = (_r(t + self.prompt_len), "do_transfer", queue)

    def do_transfer(self, t, queue):
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.phase = "transferring"
        self.queue = queue
        self.prompt = None
        self.timer = (_r(t + self.transfer_timeout), "transfer_timeout", None)

    def transfer_result(self, t, status):
        if status == "answered":
            self.transferred_to = self.queue
            self.finish("transferred", t, None)
        elif not self.fallback_used:
            self.fallback_used = True
            self.do_transfer(t, "front_desk")
        else:
            self.closing(t, "transfer_failed", "transfer_failed")

    def closing(self, t, prompt, outcome):
        self.phase = "closing"
        self.pending_outcome = outcome
        self.say(t, prompt)
        self.timer = (_r(t + self.prompt_len), "close", None)

    def start_vm(self, t):
        self.phase = "vm_play"
        self.say(t, "voicemail")
        self.timer = (_r(t + self.vm_len), "vm_done", None)

    def fail(self, t, which):
        """Silence or no match in `verify` or `menu` (anything_else counts as menu)."""
        self.buffer = ""
        if self.counters[which] < self.max_retries:
            self.counters[which] += 1
            self.retries += 1
            if which == "verify":
                self.phase = "verify"
                self.say(t, "retry_verify")
            else:
                self.enter_menu(t, "retry_menu")
        else:
            self.start_transfer(t, "front_desk")

    def add_pin_digits(self, t, digits):
        self.buffer += digits
        if len(self.buffer) >= len(self.pin):
            self.pin_attempt(t, self.buffer)
        else:  # wait for the rest; the silence clock starts once the prompt is over
            start = t if self.prompt_end is None else max(t, self.prompt_end)
            self.timer = (_r(start + self.no_input), "no_input", None)

    def pin_attempt(self, t, digits):
        self.buffer = ""
        if digits == self.pin:
            self.verified = True
            self.enter_menu(t)
            return
        self.wrong_pins += 1
        if self.wrong_pins >= MAX_WRONG_PINS:
            self.closing(t, "goodbye", "verify_failed")
        else:
            self.say(t, "retry_verify")

    def act(self, t, intent):
        if intent == "hours":
            self.phase = "anything_else"
            self.step("anything_else")
            self.say(t, "hours")
        else:
            self.start_transfer(t, INTENT_QUEUE[intent])

    # ---- timers -----------------------------------------------------------------------------
    def advance(self, t, inclusive=False):
        while self.timer is not None and self.phase != "done":
            deadline, kind, data = self.timer
            if deadline > t or (deadline == t and not inclusive):
                return
            self.timer = None
            self.fire(deadline, kind, data)

    def fire(self, t, kind, data):
        if kind == "amd":
            self.amd = "unknown"
            self.greet(t)
        elif kind == "beep":
            self.start_vm(t)
        elif kind == "vm_done":
            self.agent_hangup(t, "voicemail_left")
        elif kind == "do_transfer":
            self.do_transfer(t, data)
        elif kind == "transfer_timeout":
            self.transfer_result(t, "no_answer")
        elif kind == "close":
            self.agent_hangup(t, self.pending_outcome)
        elif kind == "no_input":
            if self.phase == "verify":
                if self.buffer:  # a partial PIN, then silence: check what was entered
                    self.pin_attempt(t, self.buffer)
                else:
                    self.fail(t, "verify")
            elif self.phase in ("menu", "anything_else"):
                self.fail(t, "menu")

    # ---- events -----------------------------------------------------------------------------
    def connect(self, t):
        self.connected = True
        self.phase = "detect"
        self.step("detect")
        self.timer = (_r(t + self.amd_timeout), "amd", None)

    def on_event(self, ev):
        t, typ = ev["t"], ev["type"]
        ph = self.phase
        if ph == "done":
            return
        if typ == "hangup":
            if ph == "closing":
                self.finish(self.pending_outcome, t, "caller")
            else:
                self.finish("abandoned", t, "caller")
            return
        if ph == "detect":
            if typ == "amd":
                self.amd = ev["result"]
                if ev["result"] == "machine":
                    self.step("vm")
                    if not self.leave_voicemail:
                        self.agent_hangup(t, "voicemail_skipped")
                    else:
                        self.phase = "vm_wait"
                        self.timer = (_r(t + self.beep_timeout), "beep", None)
                else:
                    self.greet(t)
            elif typ == "user":
                toks = _tokens(ev["text"])
                if self.ignorable(toks, ev["conf"]):
                    return  # a filler or noise does not prove a person; keep waiting for AMD
                self.amd = "human"
                self.greet(t)
                digits = _digits(toks)
                if digits:  # the caller answered with (part of) their PIN
                    self.add_pin_digits(t, digits)
            elif typ == "dtmf":
                self.amd = "human"
                self.greet(t)
                if ev["digit"].isdigit():
                    self.add_pin_digits(t, ev["digit"])
            return
        if ph == "vm_wait":
            if typ == "beep":
                self.start_vm(t)
            return
        if ph == "transferring":
            if typ == "transfer":
                self.transfer_result(t, ev["status"])
            return
        if ph in ("verify", "menu", "anything_else"):
            if typ == "user":
                self.on_speech(t, ev["text"], ev["conf"])
            elif typ == "dtmf":
                self.on_key(t, ev["digit"])
        # vm_play, notice, closing: input is ignored

    def ignorable(self, toks, conf):
        return all(tok in FILLERS for tok in toks) or conf < self.min_conf

    def on_speech(self, t, text, conf):
        toks = _tokens(text)
        filler = all(tok in FILLERS for tok in toks)
        low = conf < self.min_conf
        if self.playing(t):
            if filler or low:
                return
            self.interrupts.append({"t": _r(t), "prompt": self.prompt})
            self.prompt_end = t
        elif filler:
            return
        ph = self.phase
        which = "verify" if ph == "verify" else "menu"
        if low:
            self.fail(t, which)
            return
        if ph == "verify":
            digits = _digits(toks)
            if digits:
                self.add_pin_digits(t, digits)
            else:
                self.fail(t, "verify")
            return
        core = [tok for tok in toks if tok not in FILLERS and tok not in KEY_WORDS]
        if len(core) == 1 and DIGIT_WORDS.get(core[0], core[0]) in INTENT_KEYS:
            self.act(t, INTENT_KEYS[DIGIT_WORDS.get(core[0], core[0])])
            return
        intents = {name for name, words in INTENT_WORDS.items() if any(w in words for w in toks)}
        if len(intents) == 1:
            self.act(t, intents.pop())
            return
        if ph == "anything_else" and not intents:
            if any(tok in NO_WORDS for tok in toks):
                self.closing(t, "goodbye", "completed")
                return
            if any(tok in YES_WORDS for tok in toks):
                self.enter_menu(t, "menu")
                return
        self.fail(t, "menu")

    def on_key(self, t, key):
        if self.playing(t):
            self.interrupts.append({"t": _r(t), "prompt": self.prompt})
            self.prompt_end = t
        if self.phase == "verify":
            if key == "*":
                self.buffer = ""
                self.timer = (_r(t + self.no_input), "no_input", None)
            elif key == "#":
                if self.buffer:
                    self.pin_attempt(t, self.buffer)
                else:
                    self.fail(t, "verify")
            else:
                self.add_pin_digits(t, key)
            return
        if key in INTENT_KEYS:
            self.act(t, INTENT_KEYS[key])
        else:
            self.fail(t, "menu")


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf, prompt_len, vm_len,
                 transfer_timeout, pin, leave_voicemail)
    errors = []
    if lines is None:
        lines = []
    elif isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    last_t = None
    log_ended = False
    end_t = None

    for n, raw in enumerate(lines, 1):
        try:
            ev, code = _parse(raw)
        except Exception:
            ev, code = None, "bad_json"
        if code:
            errors.append((n, code))
            continue
        if ev is None:
            continue
        if log_ended:
            errors.append((n, "after_end"))
            continue
        t, typ = ev["t"], ev["type"]
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        if typ not in ("connect", "end") and not call.connected:
            errors.append((n, "before_connect"))  # does not move the clock
            continue
        last_t = t
        if typ == "end":
            log_ended = True
            end_t = t
            if call.connected:
                call.advance(t, inclusive=True)
            continue
        if not call.connected:
            call.connect(t)
            continue
        if typ == "connect":
            call.advance(t)
            errors.append((n, "dup_connect"))
            continue
        call.advance(t)
        if typ == "transfer" and call.phase != "transferring":
            errors.append((n, "stray_transfer"))
            continue
        try:
            call.on_event(ev)
        except Exception:  # never crash on a strange log; the line is kept as bad data
            errors.append((n, "bad_field"))

    if call.phase != "done":
        stop = end_t if log_ended else last_t
        call.outcome = "incomplete" if call.connected else "no_answer"
        call.ended_at = None if stop is None else _r(stop)
        call.hung_up_by = None

    return {
        "outcome": call.outcome,
        "ended_at": call.ended_at,
        "hung_up_by": call.hung_up_by,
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
    if t is None:
        return "-"
    try:
        return "%.3f" % float(t)
    except (TypeError, ValueError):
        return str(t)


def summary(result: dict) -> str:
    r = result or {}
    outcome = r.get("outcome") or "-"
    head = "outcome: %s" % outcome
    if r.get("transferred_to"):
        head += " -> %s" % r["transferred_to"]
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        head,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            r.get("amd") or "-", "yes" if r.get("verified") else "no", r.get("retries", 0) or 0,
            len(r.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"),
    ]
    rows = []
    for a in r.get("actions") or []:
        do = a.get("do", "")
        detail = a.get("prompt") if do == "say" else a.get("to") if do == "transfer" else ""
        t = a.get("t")
        rows.append(("%.3f" % t if _is_number(t) else _fmt_t(t), do, detail or ""))
    width = max([6] + [len(ts) for ts, _, _ in rows])  # times >= 100 s widen the column
    out.append("%*s  %-8s  %s" % (width, "t", "action", "detail"))
    for ts, do, detail in rows:
        out.append(("%*s  %-8s  %s" % (width, ts, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for line_no, code in errors:
            out.append("  line %s: %s" % (line_no, code))
    return "\n".join(out)
