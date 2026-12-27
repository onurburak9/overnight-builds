"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a short text report.

Decisions this module makes where the brief is silent (see the report):

* Time ties: an event at the same instant as a *wait* deadline (AMD, beep,
  no-input, transfer timeout) wins, so an answer "up to" a timeout counts.
  Things the agent itself scheduled (end of a prompt that leads to a transfer
  or hangup, end of the voicemail) happen before an event at the same instant.
  At ``end`` every deadline up to and including its time fires.
* A prompt plays over ``[start, start + prompt_len)``.  Speech or a key press
  in that window interrupts it (it stops at once), except filler words and
  speech under ``min_conf``, which are ignored.  Only the listening prompts
  (greet_verify, retry_verify, menu, retry_menu, hours) can be interrupted;
  anything said over the others is ignored.
* Outside a prompt, filler is ignored and low-confidence speech is a no-match.
* During detection, speech that could not interrupt a prompt (filler, empty
  text, under ``min_conf``) does not count as speaking first; a key press does
  count (the key itself is not used as a PIN digit).  An AMD timeout records
  ``amd: "unknown"`` and goes on as a human.
* ``retries`` counts the retry prompts said (retry_verify, retry_menu).  The
  hand-off after ``max_retries`` counts silences and no-matches per step; a
  wrong PIN re-prompts but counts only toward the three-wrong-PIN limit.
* After ``hours`` the agent listens (step ``anything_else``): yes goes back to
  the menu, no says goodbye (``completed``), a menu choice is taken directly,
  and silence or anything else re-prompts with ``retry_menu`` like any prompt
  (so ``max_retries`` of them hand off to ``front_desk``).  A caller hang-up
  there is ``completed``.
* Any failed first transfer (including one to ``front_desk``) is retried once
  at ``front_desk`` straight away; if that fails too the agent gives up.
* Spoken PINs: digits and digit words, with "oh"/"o" read as zero when other
  digits are present; keys already pressed are joined with spoken digits.
  A spoken utterance is one complete attempt.
* Menu speech: a keyword right after "not"/"dont"/"never" is skipped; billing,
  cancel or hours wins over an agent word; "press one"/"option 2" work.
* ``"conf": null`` is read as conf absent; a leading UTF-8 BOM is stripped.
  Numbers too large for a float are ``bad_t`` / ``bad_field``.
"""

import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_KEYS = "0123456789*#"

LISTEN_PROMPTS = frozenset(["greet_verify", "retry_verify", "menu", "retry_menu", "hours"])
RETRY_PROMPTS = frozenset(["retry_verify", "retry_menu"])
LISTEN_STEPS = frozenset(["verify", "menu", "anything_else"])

MAX_WRONG_PINS = 3

FILLERS = frozenset([
    "uh", "uhh", "um", "umm", "uhm", "er", "erm", "ah", "eh", "oh", "hmm", "hm",
    "mm", "mmm", "mhm", "uhhuh", "ok", "okay", "k",
])

DIGIT_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}

MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}

INTENT_WORDS = {
    "billing": ("billing", "bill", "bills", "payment", "payments", "pay", "invoice", "charge", "charges"),
    "cancel": ("cancel", "cancellation", "canceling", "cancelling", "unsubscribe"),
    "hours": ("hours", "hour", "open", "opening"),
    "agent": ("agent", "representative", "operator", "person", "human", "someone"),
}

QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

NEGATIVE_WORDS = frozenset(["no", "nope", "nah", "nothing", "bye", "goodbye", "thanks", "done"])
NEGATIVE_PHRASES = (("thats", "all"), ("thats", "it"), ("thank", "you"), ("all", "set"))
AFFIRMATIVE_WORDS = frozenset(["yes", "yeah", "yep", "yup", "sure", "please", "another", "more"])


def _round(x):
    return round(x, 9)


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _finite_number(v):
    """True for a real (non-bool) number that fits in a finite float."""
    if not _is_number(v):
        return False
    try:
        return math.isfinite(float(v))
    except (OverflowError, ValueError):
        return False


def _tokens(text):
    text = text.lower().replace("'", "").replace("\u2019", "")
    text = text.replace("uh-huh", "uhhuh").replace("uh huh", "uhhuh")
    return re.findall(r"[a-z0-9]+", text)


def _is_filler(text):
    toks = _tokens(text)
    return all(tok in FILLERS for tok in toks)  # empty speech counts as noise


def _digits(text):
    toks = _tokens(text)
    has_digit = any(tok.isdigit() or tok in DIGIT_WORDS for tok in toks)
    out = []
    for tok in toks:
        if tok.isdigit():
            out.append(tok)
        elif tok in DIGIT_WORDS:
            out.append(DIGIT_WORDS[tok])
        elif has_digit and tok in ("oh", "o"):
            out.append("0")  # "one two oh four"; a lone "oh" stays filler
    return "".join(out)


NEGATORS = frozenset(["not", "dont", "never"])
KEY_LEADS = frozenset(["press", "pressing", "option", "number", "key", "push"])


def _menu_intent(text):
    toks = _tokens(text)
    found = []
    for i, tok in enumerate(toks):
        if i > 0 and toks[i - 1] in NEGATORS:
            continue  # "not billing"
        for intent, words in INTENT_WORDS.items():
            if tok in words and intent not in found:
                found.append(intent)
    specific = [x for x in found if x != "agent"]
    if specific:
        return specific[0]  # "a person to help with my bill" is billing
    if found:
        return found[0]
    keys = [DIGIT_WORDS.get(tok, tok) for tok in toks]
    if len(toks) == 1:
        return MENU_KEYS.get(keys[0])
    if len(toks) == 2 and toks[0] in KEY_LEADS:
        return MENU_KEYS.get(keys[1])  # "press one", "option 2"
    return None


def _has_phrase(toks, phrase):
    n = len(phrase)
    return any(tuple(toks[i:i + n]) == phrase for i in range(len(toks) - n + 1))


def _is_negative(text):
    toks = _tokens(text)
    if any(tok in NEGATIVE_WORDS for tok in toks):
        return True
    return any(_has_phrase(toks, p) for p in NEGATIVE_PHRASES)


def _is_affirmative(text):
    return any(tok in AFFIRMATIVE_WORDS for tok in _tokens(text))


def _validate(ev):
    """Return an error code for a parsed line, or None if it is a well-formed event."""
    if not isinstance(ev, dict):
        return "bad_json"
    t = ev.get("t")
    if not _finite_number(t) or t < 0:
        return "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return "bad_type"
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS or not isinstance(ev.get("result"), str):
            return "bad_field"
    elif typ == "user":
        if not isinstance(ev.get("text"), str):
            return "bad_field"
        if "conf" in ev and ev["conf"] is None:
            del ev["conf"]  # "conf": null is read as conf absent
        if "conf" in ev:
            conf = ev["conf"]
            if not _finite_number(conf) or conf < 0 or conf > 1:
                return "bad_field"
    elif typ == "dtmf":
        d = ev.get("digit")
        if _is_number(d) and isinstance(d, int) and 0 <= d <= 9:
            ev["digit"] = str(d)
        elif not (isinstance(d, str) and len(d) == 1 and d in DTMF_KEYS):
            return "bad_field"
    elif typ == "transfer":
        if not isinstance(ev.get("status"), str) or ev.get("status") not in TRANSFER_STATUSES:
            return "bad_field"
    return None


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
        self.prompt = None        # (id, start, end) of the prompt now playing
        self.timer = None         # (deadline, kind, inclusive, arg)
        self.tries = 0            # silences / no-matches in the current step
        self.wrong_pins = 0
        self.buffer = ""
        self.pending_transfer = None
        self.fallback_used = False
        self.final_outcome = None  # set once a closing prompt (goodbye / transfer_failed) starts

    # ----- primitives -------------------------------------------------
    def enter(self, step):
        self.step = step
        self.tries = 0
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def say(self, t, pid):
        self.actions.append({"t": t, "do": "say", "prompt": pid})
        self.prompt = (pid, t, _round(t + self.prompt_len))
        if pid in RETRY_PROMPTS:
            self.retries += 1

    def listen(self):
        """Wait for input: no_input runs from the end of the current prompt."""
        self.timer = (_round(self.prompt[2] + self.no_input), "no_input", False, None)

    def finish(self, t, outcome, by):
        self.done = True
        self.outcome = outcome
        self.ended_at = t
        self.hung_up_by = by
        self.timer = None
        self.prompt = None
        self.pending_transfer = None

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": t, "do": "hangup"})
        self.finish(t, outcome, "agent")

    def close(self, t, pid, outcome):
        self.final_outcome = outcome
        self.say(t, pid)
        self.timer = (self.prompt[2], "hangup", True, None)

    def playing(self, t):
        return self.prompt is not None and self.prompt[1] <= t < self.prompt[2]

    # ----- timers -----------------------------------------------------
    def advance(self, t, inclusive_all=False):
        while not self.done and self.timer is not None:
            deadline, kind, inclusive, arg = self.timer
            if deadline < t or ((inclusive or inclusive_all) and deadline <= t):
                self.timer = None
                self.fire(deadline, kind, arg)
            else:
                break

    def fire(self, t, kind, arg):
        if kind == "amd_timeout":
            self.amd = "unknown"
            self.human(t)
        elif kind == "beep_timeout":
            self.start_voicemail(t)
        elif kind == "vm_done":
            self.agent_hangup(t, "voicemail_left")
        elif kind == "hangup":
            self.agent_hangup(t, self.final_outcome)
        elif kind == "do_transfer":
            self.do_transfer(t, arg)
        elif kind == "transfer_timeout":
            self.transfer_result(t, "no_answer")
        elif kind == "no_input":
            self.prompt = None
            self.on_no_input(t)

    # ----- detection and voicemail -------------------------------------
    def connect(self, t):
        self.connected = True
        self.enter("detect")
        self.timer = (_round(t + self.amd_timeout), "amd_timeout", False, None)

    def human(self, t):
        self.enter("verify")
        self.say(t, "greet_verify")
        self.listen()

    def machine(self, t):
        if not self.leave_voicemail:
            self.timer = None
            self.agent_hangup(t, "voicemail_skipped")
            return
        self.enter("vm")
        self.timer = (_round(t + self.beep_timeout), "beep_timeout", False, None)

    def start_voicemail(self, t):
        self.say(t, "voicemail")
        self.timer = (_round(t + self.vm_len), "vm_done", True, None)

    # ----- transfers --------------------------------------------------
    def start_transfer(self, t, target):
        self.enter("transfer")
        self.buffer = ""
        self.say(t, "transfer_notice")
        self.timer = (self.prompt[2], "do_transfer", True, target)

    def do_transfer(self, t, target):
        self.actions.append({"t": t, "do": "transfer", "to": target})
        self.pending_transfer = target
        self.timer = (_round(t + self.transfer_timeout), "transfer_timeout", False, None)

    def transfer_result(self, t, status):
        target = self.pending_transfer
        self.pending_transfer = None
        self.timer = None
        if status == "answered":
            self.transferred_to = target
            self.finish(t, "transferred", None)
        elif not self.fallback_used:
            self.fallback_used = True
            self.do_transfer(t, "front_desk")
        else:
            self.close(t, "transfer_failed", "transfer_failed")

    # ----- dialogue ---------------------------------------------------
    def listening(self):
        return self.step in LISTEN_STEPS and self.final_outcome is None

    def barge_in(self, t):
        """Record an interrupt if a listening prompt is playing; stop it."""
        if self.playing(t) and self.prompt[0] in LISTEN_PROMPTS:
            self.interrupts.append({"t": t, "prompt": self.prompt[0]})
            self.prompt = None

    def on_user(self, t, text, conf):
        if self.step == "detect":
            if _is_filler(text) or conf < self.min_conf:
                return  # noise or a low-confidence hit does not decide AMD
            self.amd = "human"
            self.timer = None
            self.human(t)
            return
        if not self.listening():
            return
        filler = _is_filler(text)
        low = conf < self.min_conf
        if self.playing(t):
            if filler or low:
                return
            self.barge_in(t)
        else:
            if filler:
                return
            if low:
                self.prompt = None
                self.no_match(t)
                return
        self.prompt = None
        if self.step == "verify":
            digits = _digits(text)
            keyed, self.buffer = self.buffer, ""
            if digits:
                self.pin_attempt(t, keyed + digits)  # keys "1","2" then "34"
            else:
                self.no_match(t)
        elif self.step == "menu":
            intent = _menu_intent(text)
            if intent:
                self.route(t, intent)
            else:
                self.no_match(t)
        elif self.step == "anything_else":
            intent = _menu_intent(text)
            if intent:
                self.route(t, intent)
            elif _is_negative(text):
                self.close(t, "goodbye", "completed")
            elif _is_affirmative(text):
                self.enter("menu")
                self.say(t, "menu")
                self.listen()
            else:
                self.no_match(t)

    def on_dtmf(self, t, digit):
        if self.step == "detect":
            self.amd = "human"  # a key press is as clear a sign as speech
            self.timer = None
            self.human(t)
            return
        if not self.listening():
            return
        self.barge_in(t)
        self.prompt = None
        if self.step == "verify":
            if digit == "*":
                self.buffer = ""
                self.timer = (_round(t + self.no_input), "no_input", False, None)
            elif digit == "#":
                if self.buffer:
                    entered, self.buffer = self.buffer, ""
                    self.pin_attempt(t, entered)
                else:
                    self.no_match(t)
            else:
                self.buffer += digit
                if len(self.buffer) >= len(self.pin):
                    entered, self.buffer = self.buffer, ""
                    self.pin_attempt(t, entered)
                else:
                    self.timer = (_round(t + self.no_input), "no_input", False, None)
        else:
            intent = MENU_KEYS.get(digit)
            if intent:
                self.route(t, intent)
            else:
                self.no_match(t)

    def pin_attempt(self, t, entered):
        if entered == self.pin:
            self.verified = True
            self.enter("menu")
            self.say(t, "menu")
            self.listen()
            return
        self.wrong_pins += 1
        if self.wrong_pins >= MAX_WRONG_PINS:
            self.close(t, "goodbye", "verify_failed")
        else:
            self.say(t, "retry_verify")
            self.listen()

    def route(self, t, intent):
        if intent == "hours":
            self.enter("anything_else")
            self.say(t, "hours")
            self.listen()
        else:
            self.start_transfer(t, QUEUES[intent])

    def on_no_input(self, t):
        if self.step == "verify" and self.buffer:
            entered, self.buffer = self.buffer, ""
            self.pin_attempt(t, entered)
        else:
            self.no_match(t)

    def no_match(self, t):
        self.tries += 1
        if self.tries > self.max_retries:
            self.start_transfer(t, "front_desk")
            return
        self.say(t, "retry_verify" if self.step == "verify" else "retry_menu")
        self.listen()

    def on_hangup(self, t):
        if self.final_outcome is not None:
            outcome = self.final_outcome
        elif self.step == "anything_else":
            outcome = "completed"
        else:
            outcome = "abandoned"
        self.finish(t, outcome, "caller")


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True):
    """Replay one call's event log and return what the agent did and how the call ended."""
    if isinstance(lines, (str, bytes)):
        lines = lines.splitlines()
    try:
        lines = list(lines) if lines is not None else []
    except TypeError:
        lines = [lines]
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    errors = []
    last_t = None
    end_t = None
    log_ended = False

    for number, raw in enumerate(lines, 1):
        if isinstance(raw, bytes):
            try:
                raw = raw.decode("utf-8")
            except UnicodeDecodeError:
                errors.append((number, "bad_json"))
                continue
        if not isinstance(raw, str):
            errors.append((number, "bad_json"))
            continue
        stripped = raw.lstrip("\ufeff").strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            ev = json.loads(stripped)
        except (ValueError, RecursionError):
            errors.append((number, "bad_json"))
            continue
        code = _validate(ev)
        if code:
            errors.append((number, code))
            continue
        if log_ended:
            errors.append((number, "after_end"))
            continue
        t = float(ev["t"])
        if last_t is not None and t < last_t:
            errors.append((number, "out_of_order"))
            continue
        last_t = t
        typ = ev["type"]

        if typ == "end":
            log_ended = True
            end_t = t
            if call.connected:
                call.advance(t, inclusive_all=True)
            continue

        call.advance(t)

        if typ == "connect":
            if call.connected:
                errors.append((number, "dup_connect"))
            else:
                call.connect(t)
            continue
        if not call.connected:
            errors.append((number, "before_connect"))
            continue
        if typ == "transfer":
            if call.done or call.pending_transfer is None:
                errors.append((number, "stray_transfer"))
            else:
                call.transfer_result(t, ev["status"])
            continue
        if call.done:
            continue
        if typ == "amd":
            if call.step == "detect":
                call.timer = None
                call.amd = ev["result"]
                if ev["result"] == "machine":
                    call.machine(t)
                else:
                    call.human(t)
        elif typ == "beep":
            if call.step == "vm" and call.timer is not None and call.timer[1] == "beep_timeout":
                call.start_voicemail(t)
        elif typ == "user":
            conf = ev.get("conf", 1.0)
            call.on_user(t, ev["text"], conf)
        elif typ == "dtmf":
            call.on_dtmf(t, ev["digit"])
        elif typ == "hangup":
            call.on_hangup(t)

    if not call.connected:
        outcome, ended_at, by = "no_answer", (end_t if log_ended else last_t), None
    elif not call.done:
        outcome, ended_at, by = "incomplete", (end_t if log_ended else last_t), None
    else:
        outcome, ended_at, by = call.outcome, call.ended_at, call.hung_up_by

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
    if _is_number(t):
        return "%.3f" % t
    return "-"


def summary(result):
    """Render a run_call result as the CALL SUMMARY text."""
    outcome = result.get("outcome") or "-"
    if result.get("transferred_to"):
        outcome = "%s -> %s" % (outcome, result["transferred_to"])
    errors = result.get("errors") or []
    interrupts = result.get("interrupts") or []
    out = [
        "CALL SUMMARY",
        "outcome: %s" % outcome,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            result.get("amd") or "-",
            "yes" if result.get("verified") else "no",
            result.get("retries", 0),
            len(interrupts),
            len(errors),
        ),
        "ended: %s  by: %s" % (_fmt_t(result.get("ended_at")), result.get("hung_up_by") or "-"),
        "%6s  %-8s  %s" % ("t", "action", "detail"),
    ]
    for a in result.get("actions") or []:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        t = a.get("t")
        tt = "%6.3f" % t if _is_number(t) else "%6s" % "-"
        out.append(("%s  %-8s  %s" % (tt, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for number, code in errors:
            out.append("  line %s: %s" % (number, code))
    return "\n".join(out)
