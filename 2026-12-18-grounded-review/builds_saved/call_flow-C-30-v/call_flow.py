"""Replay one outbound voice-agent call from its JSON Lines event log.

Decisions where the brief is open (kept consistent throughout):

* Line numbers are 1-based positions in ``lines`` (blank and ``#`` lines count).
* Checks run in the order the brief lists the codes and a line gets one code:
  bad_json, bad_t, bad_type, bad_field, out_of_order (t lower than the last
  accepted t; equal is fine), after_end, before_connect, dup_connect,
  stray_transfer. Rejected lines are ignored: they change no state and do not
  move the clock.
* Time: an input at exactly a timeout's deadline is in time. The agent's own
  scheduled steps (transfer after the notice, hangup after a closing prompt)
  happen before any event at the same time.
* Speech is "during" a prompt when t < prompt start + length. Empty text is
  always ignored. Fillers ("uh", "ok", ...) and speech under ``min_conf`` are
  ignored during a prompt (no barge-in) and are an ordinary reply after it
  (low confidence -> no-match; a filler goes through normal matching, which
  usually means no-match). Keys always barge in.
* AMD timeout or ``unknown`` -> treated as human (amd field "unknown"); a key or
  confident, non-filler speech before the AMD result -> "human". Fillers and
  low-confidence speech in detect do not decide anything.
* A beep heard before the AMD result is remembered: a later ``machine`` result
  leaves the voicemail at once. No beep within ``beep_timeout`` -> the
  voicemail is left anyway at the deadline. ``leave_voicemail=False`` -> hang
  up at once (voicemail_skipped).
* PIN: digits spoken (digits or number words) or keyed (4 keys, or ``#`` to
  submit early, ``*`` clears). Speech is a PIN attempt only when it holds
  exactly ``len(pin)`` digits (other speech is a no-match); ``#`` or a timeout
  with keys pending is an attempt. Three wrong attempts -> goodbye,
  verify_failed. A wrong PIN is not a retry (it has its own limit).
* ``retries`` counts silence / no-match re-prompts. The count toward
  ``max_retries`` is consecutive and resets when the caller gives a real answer
  (a PIN attempt, right or wrong, or a menu / yes / no choice); one more failure
  after ``max_retries`` re-prompts -> front_desk.
* ``hours`` is followed by the anything_else step (yes -> menu, no -> goodbye,
  a menu choice is taken directly, silence / no-match -> retry_menu).
* Failed transfer (busy / no_answer / failed / ``transfer_timeout``) retries
  front_desk once, at once and silently, whatever the first queue was (also
  when it was front_desk); a second failure says transfer_failed and hangs up.
* Bad parameters (wrong type, NaN, infinite, negative) fall back to defaults.
* A caller hangup during goodbye / transfer_failed keeps that outcome;
  any other caller hangup mid-call is ``abandoned``. A log that stops before
  the call is over is ``incomplete`` (``no_answer`` if it never connected).
"""

import copy
import json
import math
import re

TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

INTERRUPTIBLE = ("greet_verify", "retry_verify", "menu", "retry_menu", "hours")

FILLERS = {"uh", "um", "umm", "uhm", "er", "erm", "ah", "hmm", "hm", "mm",
           "mhm", "ok", "okay", "k"}

NUMBER_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
                "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}

INTENT_WORDS = {
    "billing": {"bill", "bills", "billing", "payment", "payments", "pay",
                "invoice", "invoices", "charge", "charges"},
    "cancel": {"cancel", "cancellation", "canceling", "cancelling",
               "unsubscribe"},
    "hours": {"hours", "opening"},
    "agent": {"agent", "representative", "rep", "person", "human", "operator",
              "someone", "somebody"},
}
INTENT_PHRASES = {"hours": ("what time", "are you open", "you open",
                            "open today", "open tomorrow")}
KEY_LEAD_WORDS = {"press", "pressing", "option", "number", "key", "dial"}
KEY_INTENTS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
INTENT_QUEUES = {"billing": "billing", "cancel": "retention",
                 "agent": "front_desk"}

YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please", "another"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done"}
NO_PHRASES = ("that's all", "thats all", "that's it", "thats it", "all set",
              "i'm good", "im good")

MAX_WRONG_PINS = 3


def _tokens(text):
    return re.sub(r"[^a-z0-9']+", " ", text.lower()).split()


def _is_filler(text):
    toks = _tokens(text)
    return not toks or all(tok.strip("'") in FILLERS for tok in toks)


def _spoken_digits(text):
    toks = _tokens(text)
    real = False
    out = []
    for tok in toks:
        tok = tok.strip("'")
        if tok.isdigit():
            out.append(tok)
            real = True
        elif tok in NUMBER_WORDS:
            out.append(NUMBER_WORDS[tok])
            real = True
        elif tok == "oh":
            out.append("0")
    return "".join(out) if real else ""


def _intent(text):
    toks = [tok.strip("'") for tok in _tokens(text)]
    joined = " " + " ".join(toks) + " "
    found = set()
    for name, words in INTENT_WORDS.items():
        if any(tok in words for tok in toks):
            found.add(name)
    for name, phrases in INTENT_PHRASES.items():
        if any(" " + p + " " in joined for p in phrases):
            found.add(name)
    if len(toks) == 1:
        tok = NUMBER_WORDS.get(toks[0], toks[0])
        if tok in KEY_INTENTS:
            found.add(KEY_INTENTS[tok])
    for lead, tok in zip(toks, toks[1:]):
        if lead in KEY_LEAD_WORDS:
            tok = NUMBER_WORDS.get(tok, tok)
            if tok in KEY_INTENTS:
                found.add(KEY_INTENTS[tok])
    if len(found) == 1:
        return found.pop()
    return None


def _yes_no(text):
    raw = " " + " ".join(_tokens(text)) + " "
    toks = [tok.strip("'") for tok in _tokens(text)]
    if any(" " + p + " " in raw for p in NO_PHRASES):
        return "no"
    has_no = any(tok in NO_WORDS for tok in toks)
    has_yes = any(tok in YES_WORDS for tok in toks)
    if has_no and not has_yes:
        return "no"
    if has_yes and not has_no:
        return "yes"
    return None


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if math.isnan(value) or math.isinf(value):
        return None
    return value


def _parse(raw):
    """Return (event, None) or (None, code)."""
    if not isinstance(raw, str):
        return None, "bad_json"
    try:
        ev = json.loads(raw)
    except (ValueError, RecursionError):
        return None, "bad_json"
    if not isinstance(ev, dict):
        return None, "bad_json"
    t = _number(ev.get("t"))
    if t is None or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in TYPES:
        return None, "bad_type"
    out = {"t": t, "type": typ}
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS:
            return None, "bad_field"
        out["result"] = ev["result"]
    elif typ == "user":
        text = ev.get("text")
        if not isinstance(text, str):
            return None, "bad_field"
        conf = ev.get("conf")
        if conf is None:
            conf = 1.0
        else:
            conf = _number(conf)
            if conf is None or conf < 0 or conf > 1:
                return None, "bad_field"
        out["text"] = text
        out["conf"] = conf
    elif typ == "dtmf":
        digit = ev.get("digit")
        if isinstance(digit, int) and not isinstance(digit, bool) \
                and 0 <= digit <= 9:
            digit = str(digit)
        if not isinstance(digit, str) or len(digit) != 1 \
                or digit not in DTMF_DIGITS:
            return None, "bad_field"
        out["digit"] = digit
    elif typ == "transfer":
        if ev.get("status") not in TRANSFER_STATUSES:
            return None, "bad_field"
        out["status"] = ev["status"]
    return out, None


def _param(value, default, integer=False):
    """A usable non-negative number, else the default."""
    if integer and isinstance(value, float) and value.is_integer():
        value = int(value)
    if integer:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return default
        return value
    num = _number(value)
    if num is None or num < 0:
        return float(default)
    return num


class _Call:
    def __init__(self, amd_timeout, beep_timeout, no_input, max_retries,
                 min_conf, prompt_len, vm_len, transfer_timeout, pin,
                 leave_voicemail):
        self.amd_timeout = _param(amd_timeout, 3.0)
        self.beep_timeout = _param(beep_timeout, 5.0)
        self.no_input = _param(no_input, 5.0)
        self.max_retries = _param(max_retries, 2, integer=True)
        self.min_conf = _param(min_conf, 0.6)
        self.prompt_len = _param(prompt_len, 2.0)
        self.vm_len = _param(vm_len, 12.0)
        self.transfer_timeout = _param(transfer_timeout, 20.0)
        self.pin = pin if isinstance(pin, str) else str(pin)
        self.leave_voicemail = bool(leave_voicemail)

        self.connected = False
        self.finished = False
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

        self.step = None
        self.timer = None          # (deadline, inclusive, callback)
        self.prompt = None
        self.prompt_end = None
        self.keys = ""
        self.wrong_pins = 0
        self.fails = 0             # consecutive re-prompts
        self.closing = None        # outcome waiting on the agent's hangup
        self.keep_on_caller_hangup = False
        self.queue = None
        self.transfer_pending = False
        self.fallback_used = False
        self.beep_heard = False

    # ----- bookkeeping -------------------------------------------------
    def enter(self, step):
        self.step = step
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def finish(self, outcome, by, t):
        self.finished = True
        self.outcome = outcome
        self.hung_up_by = by
        self.ended_at = t
        self.timer = None
        self.transfer_pending = False
        self.closing = None

    def say(self, t, prompt, length=None):
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = t + (self.prompt_len if length is None else length)
        self.keys = ""

    def wait_input(self):
        self.timer = (self.prompt_end + self.no_input, False, self.on_no_input)

    def close(self, t, prompt, outcome, length=None, keep=True):
        self.say(t, prompt, length)
        self.closing = outcome
        self.keep_on_caller_hangup = keep
        self.timer = (self.prompt_end, True, self.on_agent_hangup)

    def advance(self, t):
        while self.timer is not None:
            deadline, inclusive, callback = self.timer
            if deadline < t or (inclusive and deadline <= t):
                self.timer = None
                callback(deadline)
            else:
                break

    # ----- timer callbacks ---------------------------------------------
    def on_amd_timeout(self, t):
        self.amd = "unknown"
        self.greet(t)

    def on_beep_timeout(self, t):
        self.leave_vm(t)

    def on_no_input(self, t):
        if self.step == "verify" and self.keys:
            self.pin_attempt(t, self.keys)
        else:
            self.no_match(t)

    def on_agent_hangup(self, t):
        self.actions.append({"t": t, "do": "hangup"})
        self.finish(self.closing, "agent", t)

    def on_transfer_start(self, t):
        self.actions.append({"t": t, "do": "transfer", "to": self.queue})
        self.transfer_pending = True
        self.timer = (t + self.transfer_timeout, False, self.on_transfer_timeout)

    def on_transfer_timeout(self, t):
        self.transfer_result(t, "no_answer")

    # ----- flow ----------------------------------------------------------
    def connect(self, t):
        self.connected = True
        self.enter("detect")
        self.timer = (t + self.amd_timeout, False, self.on_amd_timeout)

    def greet(self, t):
        self.enter("verify")
        self.say(t, "greet_verify")
        self.wait_input()

    def leave_vm(self, t):
        self.close(t, "voicemail", "voicemail_left", length=self.vm_len,
                   keep=False)

    def on_amd(self, t, result):
        if self.step != "detect" or self.closing is not None:
            return
        self.amd = result
        self.timer = None
        if result == "machine":
            self.enter("vm")
            if not self.leave_voicemail:
                self.actions.append({"t": t, "do": "hangup"})
                self.finish("voicemail_skipped", "agent", t)
            elif self.beep_heard:
                self.leave_vm(t)
            else:
                self.timer = (t + self.beep_timeout, False,
                              self.on_beep_timeout)
        else:
            self.greet(t)

    def on_beep(self, t):
        if self.step == "detect" and not self.finished:
            self.beep_heard = True
            return
        if self.step == "vm" and self.closing is None and not self.finished:
            self.timer = None
            self.leave_vm(t)

    def start_transfer(self, t, queue):
        self.enter("transfer")
        self.queue = queue
        self.say(t, "transfer_notice")
        self.timer = (self.prompt_end, True, self.on_transfer_start)

    def transfer_result(self, t, status):
        self.transfer_pending = False
        self.timer = None
        if status == "answered":
            self.transferred_to = self.queue
            self.finish("transferred", None, t)
        elif not self.fallback_used:
            self.fallback_used = True
            self.queue = "front_desk"
            self.on_transfer_start(t)
        else:
            self.close(t, "transfer_failed", "transfer_failed")

    def advance_ok(self):
        self.fails = 0

    def no_match(self, t):
        if self.fails >= self.max_retries:
            self.start_transfer(t, "front_desk")
            return
        self.fails += 1
        self.retries += 1
        if self.step == "verify":
            self.say(t, "retry_verify")
        else:
            self.enter("menu")
            self.say(t, "retry_menu")
        self.wait_input()

    def pin_attempt(self, t, digits):
        self.keys = ""
        if digits == self.pin:
            self.verified = True
            self.advance_ok()
            self.enter("menu")
            self.say(t, "menu")
            self.wait_input()
            return
        self.advance_ok()
        self.wrong_pins += 1
        if self.wrong_pins >= MAX_WRONG_PINS:
            self.close(t, "goodbye", "verify_failed")
        else:
            self.say(t, "retry_verify")
            self.wait_input()

    def choose(self, t, intent):
        self.advance_ok()
        if intent == "hours":
            self.enter("anything_else")
            self.say(t, "hours")
            self.wait_input()
        else:
            self.start_transfer(t, INTENT_QUEUES[intent])

    def on_input(self, t, kind, value, conf=1.0):
        if self.finished or self.closing is not None:
            return
        if self.step == "detect":
            if kind == "user" and (_is_filler(value) or conf < self.min_conf):
                return
            self.timer = None
            self.amd = "human"
            self.greet(t)
            return
        if self.step not in ("verify", "menu", "anything_else"):
            return
        during = (self.prompt in INTERRUPTIBLE and self.prompt_end is not None
                  and t < self.prompt_end)
        low = False
        if kind == "user":
            if not _tokens(value):
                return
            low = conf < self.min_conf
            if during and (low or _is_filler(value)):
                return
        if during:
            self.interrupts.append({"t": t, "prompt": self.prompt})
            self.prompt_end = t
        self.timer = None
        if kind == "user":
            if low:
                self.no_match(t)
            elif self.step == "verify":
                digits = _spoken_digits(value)
                if digits and len(digits) == len(self.pin):
                    self.pin_attempt(t, digits)
                else:
                    self.no_match(t)
            else:
                intent = _intent(value)
                if intent is not None:
                    self.choose(t, intent)
                elif self.step == "anything_else":
                    answer = _yes_no(value)
                    if answer == "yes":
                        self.advance_ok()
                        self.enter("menu")
                        self.say(t, "menu")
                        self.wait_input()
                    elif answer == "no":
                        self.close(t, "goodbye", "completed")
                    else:
                        self.no_match(t)
                else:
                    self.no_match(t)
            return
        # keys
        if self.step == "verify":
            if value == "*":
                self.keys = ""
            elif value == "#":
                if self.keys:
                    self.pin_attempt(t, self.keys)
                    return
            else:
                self.keys += value
                if len(self.keys) >= len(self.pin):
                    self.pin_attempt(t, self.keys)
                    return
            self.timer = (max(t, self.prompt_end) + self.no_input, False,
                          self.on_no_input)
        else:
            intent = KEY_INTENTS.get(value)
            if intent is not None:
                self.choose(t, intent)
            else:
                self.no_match(t)

    def on_hangup(self, t):
        if self.finished:
            return
        if self.closing is not None and self.keep_on_caller_hangup:
            self.finish(self.closing, "caller", t)
        else:
            self.finish("abandoned", "caller", t)

    def result(self):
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
            "errors": self.errors,
        }


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0,
             max_retries=2, min_conf=0.6, prompt_len=2.0, vm_len=12.0,
             transfer_timeout=20.0, pin="1234", leave_voicemail=True) -> dict:
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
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

    for number, raw in enumerate(lines, 1):
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        if isinstance(raw, str):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
        ev, code = _parse(raw)
        if code is None:
            t = ev["t"]
            typ = ev["type"]
            if last_t is not None and t < last_t:
                code = "out_of_order"
            elif ended:
                code = "after_end"
            elif typ == "connect" and call.connected:
                code = "dup_connect"
            elif not call.connected and typ not in ("connect", "end"):
                code = "before_connect"
        if code is not None:
            call.errors.append((number, code))
            continue

        if typ == "connect":
            last_t = t
            call.connect(t)
            continue
        if typ == "transfer":
            # Only a transfer that is pending once the clock reaches t counts.
            # A stray one must leave no trace, so try it on a copy first.
            trial = copy.deepcopy(call)
            trial.advance(t)
            if not trial.transfer_pending:
                call.errors.append((number, "stray_transfer"))
                continue
        last_t = t
        if call.connected:
            call.advance(t)
        if typ == "end":
            ended = True
            end_t = t
        elif typ == "amd":
            call.on_amd(t, ev["result"])
        elif typ == "beep":
            call.on_beep(t)
        elif typ == "user":
            call.on_input(t, "user", ev["text"], ev["conf"])
        elif typ == "dtmf":
            call.on_input(t, "dtmf", ev["digit"])
        elif typ == "transfer":
            call.transfer_result(t, ev["status"])
        elif typ == "hangup":
            call.on_hangup(t)

    if not call.finished:
        stop = end_t if ended else last_t
        call.finish("incomplete" if call.connected else "no_answer", None,
                    stop)
    return call.result()


def _fmt_t(value):
    if value is None:
        return "-"
    try:
        return "%.3f" % float(value)
    except (TypeError, ValueError):
        return str(value)


def summary(result: dict) -> str:
    result = result or {}
    outcome = result.get("outcome") or "-"
    line = "outcome: %s" % outcome
    if result.get("transferred_to"):
        line += " -> %s" % result["transferred_to"]
    verified = "yes" if result.get("verified") else "no"
    out = [
        "CALL SUMMARY",
        line,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            result.get("amd") or "-", verified, result.get("retries") or 0,
            len(result.get("interrupts") or []),
            len(result.get("errors") or [])),
        "ended: %s  by: %s" % (_fmt_t(result.get("ended_at")),
                               result.get("hung_up_by") or "-"),
        "%6s  %-8s  %s" % ("t", "action", "detail"),
    ]
    for act in result.get("actions") or []:
        do = act.get("do", "")
        if do == "say":
            detail = act.get("prompt", "")
        elif do == "transfer":
            detail = act.get("to", "")
        else:
            detail = ""
        t = act.get("t")
        tt = "%6.3f" % t if isinstance(t, (int, float)) else "%6s" % _fmt_t(t)
        out.append(("%s  %-8s  %s" % (tt, do, detail)).rstrip())
    errors = result.get("errors") or []
    if errors:
        out.append("errors:")
        for item in errors:
            try:
                num, code = item
            except (TypeError, ValueError):
                num, code = "?", item
            out.append("  line %s: %s" % (num, code))
    return "\n".join(out)
