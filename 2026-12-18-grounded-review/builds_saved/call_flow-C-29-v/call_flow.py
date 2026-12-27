"""Replay one outbound voice-agent call from its JSON Lines event log.

Standard library only. ``run_call`` never raises on a messy log: bad lines are
recorded as ``(line_number, code)`` in ``errors`` and skipped.

Decisions where the brief is open (kept in one place so they are easy to review):

* Line numbers are 1-based positions in ``lines`` (blank and ``#`` lines count).
* Error checks run in the spec's listed order: bad_json, bad_t, bad_type, bad_field,
  out_of_order (t lower than the clock so far), after_end, before_connect
  (any event but ``end`` before the first connect), dup_connect, stray_transfer
  (a transfer status while no transfer is waiting for one). A bad line is skipped.
  A stray_transfer line still moves the clock (its timers have fired).
* Time: agent timers (AMD wait, beep wait, silence, prompt end, transfer wait)
  fire when the log moves past them. An event at exactly a deadline wins over
  the timer ("up to" is inclusive); the ``end`` event fires timers due at or
  before its time. A transfer status at the exact moment a transfer starts
  answers that transfer. Without an ``end`` line no timer fires after the last event.
* Detection: AMD human/unknown, or AMD timeout (amd = "unknown"), goes the human
  way. Any key, or user speech that is not filler or low-confidence, before the
  AMD result means human; that input is only used for detection. A beep heard
  before a "machine" result starts the voicemail as soon as that result comes.
* Voicemail: no beep within ``beep_timeout`` -> leave it at the deadline anyway.
  The agent hangs up when the voicemail ends. ``leave_voicemail=False`` -> hang
  up at once (voicemail_skipped).
* Prompts last ``prompt_len`` (voicemail lasts ``vm_len``). The caller can talk
  or key over greet_verify, retry_verify, menu, retry_menu and hours; that is an
  interrupt and cuts the prompt. Input during transfer_notice, transfer_failed,
  goodbye or voicemail is ignored. "uh"/"um"/"ok"/"okay" fillers and speech with
  ``conf < min_conf`` are ignored everywhere (no interrupt, no input, the silence
  timer keeps running).
* PIN: spoken digits or number words ("one two 3 4"), or keys, or keys then
  speech. "oh" is a 0 only next to another digit. A run of exactly ``len(pin)``
  digits in the utterance is used ("I have 2 accounts, 1234"); otherwise all its
  digits. Exactly ``len(pin)`` digits make an attempt; any other speech is "no
  match". Keys collect until ``len(pin)`` digits; ``#`` right after a keyed PIN
  is ignored (terminator); ``#`` with a partial entry or a stray key is no match;
  ``*`` clears the entry (ignored when empty). An empty ``pin`` never verifies. A wrong PIN re-prompts with retry_verify and
  does not count as a retry; the third wrong PIN -> goodbye, verify_failed.
* Retries: silence or no match re-prompts (retry_verify / retry_menu) and counts
  in ``retries``; this includes silence after the hours prompt. The count per
  step resets when a new step starts or a menu choice is taken. Once a step
  has used ``max_retries`` re-prompts, the next failure hands off to front_desk
  (transfer_notice, then the transfer when the notice ends).
* Menu: billing -> billing, cancel -> retention, agent -> front_desk (after
  transfer_notice); hours -> the hours prompt, then step anything_else. There
  "no"/"that's all" -> goodbye, completed; "yes" -> menu again; a menu choice is
  taken directly; silence or anything else -> retry_menu (counted). A word right
  after "not"/"don't" is ignored ("not done", "not billing, cancel"). With no menu
  word, one spoken option number picks it ("option one please").
* Transfer: any failure (busy / no_answer / failed, or no status within
  ``transfer_timeout``) moves at once to front_desk, once. A failure of a
  front_desk transfer (the fallback, an agent choice or a retry hand-off) or a
  second failure ->
  transfer_failed prompt, then the agent hangs up (transfer_failed). Answered
  ends the call at that time (transferred, hung_up_by None).
* Caller hangup ends the call: abandoned, unless the agent's closing prompt was
  already playing (that outcome stays, hung_up_by "caller").
* A call still running when the log ends is ``incomplete``; a log without a
  connect is ``no_answer``. ``ended_at`` is then the end line's time (or the last
  accepted event's time when there is no end line).
* ``steps`` lists the steps in the order entered (no consecutive repeats).
"""

import json
import math
import re

EVENT_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}
DTMF_KEYS = set("0123456789*#")

BARGE_PROMPTS = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}

FILLERS = {"uh", "um", "ok", "okay"}
NUMBER_WORDS = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
MENU_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "pay"},
    "cancel": {"cancel", "cancellation", "cancelling", "canceling", "cancelled"},
    "hours": {"hours", "hour", "open", "opening"},
    "agent": {"agent", "representative", "operator", "person", "human", "someone"},
}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "sure", "yup"}
NO_WORDS = {"no", "nope", "nothing", "bye", "goodbye", "done", "nah"}
NO_PHRASES = ("that's all", "thats all", "that is all", "all set", "no thanks")

MAX_WRONG_PINS = 3
_ROUND = 9


def _tokens(text):
    return re.findall(r"[a-z']+|\d+", text.lower())


def _is_filler(text):
    toks = _tokens(text)
    return not toks or all(tok in FILLERS for tok in toks)


def _digit_tok(tok):
    return tok.isdigit() or (tok in NUMBER_WORDS and tok != "oh")


def _spoken_digits(text, want=None):
    """Digits in an utterance. "oh" is a 0 only next to another digit. When one
    run of consecutive digit tokens has exactly ``want`` digits, the last such
    run is used ("I have 2 accounts, 1234" -> "1234"); otherwise all digits."""
    toks = _tokens(text)
    runs, cur = [], []
    for i, tok in enumerate(toks):
        is_digit = _digit_tok(tok)
        if tok == "oh":
            prev_d = i > 0 and _digit_tok(toks[i - 1])
            next_d = i + 1 < len(toks) and _digit_tok(toks[i + 1])
            is_digit = prev_d or next_d
        if is_digit:
            cur.append(tok if tok.isdigit() else NUMBER_WORDS[tok])
        elif cur:
            runs.append("".join(cur))
            cur = []
    if cur:
        runs.append("".join(cur))
    if want:
        exact = [r for r in runs if len(r) == want]
        if exact:
            return exact[-1]
    return "".join(runs)


NEGATORS = {"not", "don't", "dont", "never"}


def _plain_tokens(text):
    """Tokens with any word right after a negator ("not", "don't") dropped."""
    toks = _tokens(text)
    return [tok for i, tok in enumerate(toks)
            if tok not in NEGATORS and not (i > 0 and toks[i - 1] in NEGATORS)]


def _menu_intent(text):
    toks = _plain_tokens(text)
    found = [name for name, words in MENU_WORDS.items() if any(tok in words for tok in toks)]
    if len(found) == 1:
        return found[0]
    if found:
        return None
    # No menu word: one spoken option number ("option one please") picks it.
    keys = [tok if tok.isdigit() else NUMBER_WORDS[tok] for tok in toks if _digit_tok(tok)]
    if len(keys) == 1 and keys[0] in MENU_KEYS:
        return MENU_KEYS[keys[0]]
    return None


def _is_no(text):
    toks = _plain_tokens(text)
    low = " ".join(_tokens(text))
    return any(tok in NO_WORDS for tok in toks) or any(p in low for p in NO_PHRASES)


def _is_yes(text):
    return any(tok in YES_WORDS for tok in _plain_tokens(text))


def _num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _parse(raw):
    """Return (event, None) or (None, code)."""
    try:
        ev = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None, "bad_json"
    if not isinstance(ev, dict):
        return None, "bad_json"
    t = ev.get("t")
    if not _num(t) or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return None, "bad_type"
    if typ == "amd" and ev.get("result") not in AMD_RESULTS:
        return None, "bad_field"
    if typ == "user":
        if not isinstance(ev.get("text"), str):
            return None, "bad_field"
        conf = ev.get("conf")
        if conf is not None and (not _num(conf) or conf < 0 or conf > 1):
            return None, "bad_field"
    if typ == "dtmf":
        digit = ev.get("digit")
        if not isinstance(digit, str) or digit not in DTMF_KEYS:
            return None, "bad_field"
    if typ == "transfer" and ev.get("status") not in TRANSFER_STATUSES:
        return None, "bad_field"
    ev = dict(ev)
    ev["t"] = float(t)
    return ev, None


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
        self.pin = str(pin)
        self.leave_voicemail = leave_voicemail

        self.connected = False
        self.log_ended = False
        self.last_t = None
        self.phase = None  # detect, beep_wait, vm, listen, notice, transferring, closing, done
        self.timer = None  # (deadline, kind, data)
        self.prompt = None  # (id, start, end)

        self.outcome = None
        self.ended_at = None
        self.hung_up_by = None
        self.amd = None
        self.verified = False
        self.transferred_to = None
        self.step = None
        self.steps = []
        self.actions = []
        self.interrupts = []
        self.retries = 0
        self.errors = []

        self.step_retries = 0
        self.wrong_pins = 0
        self.pin_buf = ""
        self.closing_outcome = None
        self.transfer_target = None
        self.fallback_used = False
        self.beep_heard = False   # a beep came before the AMD result
        self.keyed_pin = False    # last input completed a keyed PIN (a "#" may follow)

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _r(value):
        return round(float(value), _ROUND)

    def set_step(self, step):
        if step != self.step:
            self.step = step
            self.steps.append(step)
            self.step_retries = 0

    def say(self, t, prompt, length=None):
        length = self.prompt_len if length is None else length
        self.actions.append({"t": t, "do": "say", "prompt": prompt})
        self.prompt = (prompt, t, self._r(t + length))

    def listen(self):
        """Start the silence timer for the prompt just said."""
        self.phase = "listen"
        self.timer = (self._r(self.prompt[2] + self.no_input), "no_input", None)

    def finish(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = t
        self.hung_up_by = by
        self.phase = "done"
        self.timer = None
        self.prompt = None

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": t, "do": "hangup"})
        self.finish(t, outcome, "agent")

    def close(self, t, prompt, outcome):
        self.say(t, prompt)
        self.phase = "closing"
        self.closing_outcome = outcome
        self.timer = (self.prompt[2], "hangup", None)

    # ----- flow ----------------------------------------------------------
    def start_human(self, t):
        self.set_step("verify")
        self.pin_buf = ""
        self.say(t, "greet_verify")
        self.listen()

    def start_voicemail(self, t):
        self.say(t, "voicemail", self.vm_len)
        self.phase = "vm"
        self.timer = (self.prompt[2], "vm_done", None)

    def handoff(self, t, queue):
        self.set_step("transfer")
        self.say(t, "transfer_notice")
        self.phase = "notice"
        self.timer = (self.prompt[2], "do_transfer", queue)

    def do_transfer(self, t, queue):
        self.actions.append({"t": t, "do": "transfer", "to": queue})
        self.prompt = None
        self.phase = "transferring"
        self.transfer_target = queue
        self.timer = (self._r(t + self.transfer_timeout), "transfer_timeout", None)

    def transfer_failed(self, t):
        if not self.fallback_used and self.transfer_target != "front_desk":
            self.fallback_used = True
            self.do_transfer(t, "front_desk")
        else:
            self.close(t, "transfer_failed", "transfer_failed")

    def fail(self, t, silence):
        """Silence or no match in the current step."""
        self.pin_buf = ""
        if self.step_retries < self.max_retries:
            self.step_retries += 1
            self.retries += 1
            self.say(t, "retry_verify" if self.step == "verify" else "retry_menu")
            self.listen()
        else:
            self.handoff(t, "front_desk")

    def check_pin(self, t, digits):
        self.pin_buf = ""
        if self.pin and digits == self.pin:
            self.verified = True
            self.set_step("menu")
            self.say(t, "menu")
            self.listen()
            return
        self.wrong_pins += 1
        if self.wrong_pins >= MAX_WRONG_PINS:
            self.close(t, "goodbye", "verify_failed")
        else:
            self.say(t, "retry_verify")
            self.listen()

    def menu_choice(self, t, intent):
        self.step_retries = 0
        if intent == "hours":
            self.set_step("anything_else")
            self.say(t, "hours")
            self.listen()
        else:
            self.handoff(t, QUEUES[intent])

    def fire(self, deadline, kind, data):
        self.keyed_pin = False
        if kind == "amd":
            self.amd = "unknown"
            self.start_human(deadline)
        elif kind == "beep":
            self.start_voicemail(deadline)
        elif kind == "vm_done":
            self.agent_hangup(deadline, "voicemail_left")
        elif kind == "no_input":
            self.prompt = None
            self.fail(deadline, silence=True)
        elif kind == "do_transfer":
            self.do_transfer(deadline, data)
        elif kind == "transfer_timeout":
            self.transfer_failed(deadline)
        elif kind == "hangup":
            self.agent_hangup(deadline, self.closing_outcome)

    def advance(self, t, inclusive=False):
        guard = 0
        while self.timer is not None and guard < 10000:
            deadline = self.timer[0]
            if deadline < t or (inclusive and deadline <= t):
                _, kind, data = self.timer
                self.timer = None
                self.fire(deadline, kind, data)
                guard += 1
            else:
                break

    # ----- input -----------------------------------------------------------
    def barge(self, t):
        """Record an interrupt if a prompt is playing; the prompt is cut."""
        if self.prompt is not None and self.prompt[1] <= t < self.prompt[2]:
            self.interrupts.append({"t": t, "prompt": self.prompt[0]})
        self.prompt = None

    def on_user(self, t, ev):
        text = ev["text"]
        conf = ev.get("conf")
        if _is_filler(text) or (conf is not None and conf < self.min_conf):
            return
        self.keyed_pin = False
        if self.phase == "detect":
            self.timer = None
            self.amd = "human"
            self.start_human(t)
            return
        if self.phase != "listen":
            return
        self.barge(t)
        if self.step == "verify":
            want = len(self.pin)
            digits = _spoken_digits(text, want)
            if self.pin_buf and digits and len(self.pin_buf + digits) == want:
                digits = self.pin_buf + digits  # keys then speech, e.g. "1 2" + "three four"
            if want and len(digits) == want:
                self.check_pin(t, digits)
            else:
                self.fail(t, silence=False)
        elif self.step == "menu":
            intent = _menu_intent(text)
            if intent:
                self.menu_choice(t, intent)
            else:
                self.fail(t, silence=False)
        elif self.step == "anything_else":
            intent = _menu_intent(text)
            if intent:
                self.menu_choice(t, intent)
            elif _is_no(text):
                self.close(t, "goodbye", "completed")
            elif _is_yes(text):
                self.set_step("menu")
                self.say(t, "menu")
                self.listen()
            else:
                self.fail(t, silence=False)

    def on_dtmf(self, t, digit):
        keyed_pin, self.keyed_pin = self.keyed_pin, False
        if self.phase == "detect":
            self.timer = None
            self.amd = "human"
            self.start_human(t)
            return
        if self.phase != "listen":
            return
        if digit == "#" and keyed_pin:
            return  # "#" ending a keyed PIN is not a menu or PIN input
        if digit == "*" and self.step == "verify" and not self.pin_buf:
            return  # nothing to clear
        self.barge(t)
        if self.step == "verify":
            if digit.isdigit():
                self.pin_buf += digit
                if len(self.pin_buf) >= max(len(self.pin), 1):
                    self.check_pin(t, self.pin_buf)
                    self.keyed_pin = True
                else:
                    self.timer = (self._r(t + self.no_input), "no_input", None)
            elif digit == "*":
                self.pin_buf = ""
                self.timer = (self._r(t + self.no_input), "no_input", None)
            else:
                self.fail(t, silence=False)
        else:
            intent = MENU_KEYS.get(digit)
            if intent:
                self.menu_choice(t, intent)
            else:
                self.fail(t, silence=False)

    def handle(self, lineno, ev):
        t, typ = ev["t"], ev["type"]
        if self.last_t is not None and t < self.last_t:
            self.errors.append((lineno, "out_of_order"))
            return
        if self.log_ended:
            self.errors.append((lineno, "after_end"))
            return
        if not self.connected and typ not in ("connect", "end"):
            self.errors.append((lineno, "before_connect"))
            return
        if typ == "connect" and self.connected:
            self.errors.append((lineno, "dup_connect"))
            return
        self.advance(t, inclusive=(typ == "end"))
        if (typ == "transfer" and self.timer is not None and self.timer[1] == "do_transfer"
                and self.timer[0] <= t):
            # A status at the very moment the transfer starts answers that transfer.
            _, kind, data = self.timer
            self.timer = None
            self.fire(t, kind, data)
        # The clock has moved to t (timers fired), even if the line is then rejected.
        self.last_t = t
        if typ == "transfer" and self.phase != "transferring":
            self.errors.append((lineno, "stray_transfer"))
            return

        if typ == "end":
            self.log_ended = True
            if self.phase != "done":
                self.finish(t, "incomplete" if self.connected else "no_answer", None)
            return
        if typ == "connect":
            self.connected = True
            self.phase = "detect"
            self.set_step("detect")
            self.timer = (self._r(t + self.amd_timeout), "amd", None)
            return
        if self.phase == "done":
            return
        if typ == "hangup":
            if self.phase == "closing":
                self.finish(t, self.closing_outcome, "caller")
            else:
                self.finish(t, "abandoned", "caller")
        elif typ == "amd":
            if self.phase != "detect":
                return
            self.timer = None
            result = ev["result"]
            self.amd = result
            if result == "machine":
                if self.leave_voicemail:
                    self.set_step("vm")
                    if self.beep_heard:
                        self.start_voicemail(t)
                    else:
                        self.phase = "beep_wait"
                        self.timer = (self._r(t + self.beep_timeout), "beep", None)
                else:
                    self.agent_hangup(t, "voicemail_skipped")
            else:
                self.start_human(t)
        elif typ == "beep":
            if self.phase == "detect":
                self.beep_heard = True
            elif self.phase == "beep_wait":
                self.timer = None
                self.start_voicemail(t)
        elif typ == "user":
            self.on_user(t, ev)
        elif typ == "dtmf":
            self.on_dtmf(t, ev["digit"])
        elif typ == "transfer":
            self.timer = None
            if ev["status"] == "answered":
                self.transferred_to = self.transfer_target
                self.finish(t, "transferred", None)
            else:
                self.transfer_failed(t)

    def result(self):
        if self.phase != "done":
            self.finish(self.last_t, "incomplete" if self.connected else "no_answer", None)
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


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    """Replay one call's event log and return what the agent did and how it ended."""
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf, prompt_len,
                 vm_len, transfer_timeout, pin, leave_voicemail)
    if isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    try:
        items = list(lines or [])
    except TypeError:
        items = []
    for lineno, raw in enumerate(items, start=1):
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        if not isinstance(raw, str):
            call.errors.append((lineno, "bad_json"))
            continue
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        ev, code = _parse(stripped)
        if code:
            call.errors.append((lineno, code))
            continue
        call.handle(lineno, ev)
    return call.result()


def _fmt_t(value):
    return "-" if not _num(value) else "%.3f" % value


def summary(result: dict) -> str:
    """Format a run_call result as the plain-text call summary."""
    result = result or {}
    outcome = result.get("outcome") or "-"
    line = "outcome: %s" % outcome
    if result.get("transferred_to"):
        line += " -> %s" % result["transferred_to"]
    errors = result.get("errors") or []
    out = [
        "CALL SUMMARY",
        line,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            result.get("amd") or "-",
            "yes" if result.get("verified") else "no",
            result.get("retries", 0),
            len(result.get("interrupts") or []),
            len(errors),
        ),
        "ended: %s  by: %s" % (_fmt_t(result.get("ended_at")), result.get("hung_up_by") or "-"),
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
        tt = "%6.3f" % t if _num(t) else "%6s" % "-"
        out.append(("%s  %-8s  %s" % (tt, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for err in errors:
            try:
                lineno, code = err
            except (TypeError, ValueError):
                continue
            out.append("  line %s: %s" % (lineno, code))
    return "\n".join(out)
