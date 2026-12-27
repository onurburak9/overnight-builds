"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as text.

Timing rules (decisions where the brief is silent):
- A caller/system event that lands exactly on a wait deadline (AMD, beep,
  no-input, transfer timeout) arrives in time: deadlines fire only when an
  event comes strictly later.
- A prompt occupies the half-open interval [start, start + length). Things
  that happen when a prompt finishes (start listening, place the transfer,
  hang up after goodbye/voicemail) happen at or before an event at that time.
- Only accepted events move the clock. A line rejected as before_connect,
  dup_connect or stray_transfer does not set the ordering baseline, does not
  fire timers and does not set ended_at.
- Filler ("uh", "ok", ...) and low-confidence speech never count as the
  caller speaking: not before AMD, and not as a barge-in.
- A PIN may be spoken, keyed, or both: spoken digits and keys go into one
  buffer. A full-length buffer is tried at once; a shorter one is tried when
  the caller goes quiet (no_input). "oh" reads as zero after a digit.
- Silence or no match after the hours prompt follows the general rule:
  re-prompt with retry_menu (back in the menu step), then hand off.
- `retries` counts every re-prompt played (retry_verify / retry_menu),
  wrong PINs included; only silence/no-match re-prompts count toward
  max_retries, wrong PINs have their own limit of three.
"""

import copy
import json
import math
import re

EVENT_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}
DTMF_DIGITS = set("0123456789*#")

FILLER = {"uh", "um", "uhm", "umm", "uhh", "er", "erm", "ah", "hmm", "hm", "mm",
          "mhm", "ok", "okay", "huh", "mhmm", "mmhmm", "mmm", "hmmm", "uhhuh",
          "uhuh", "ahh", "oh"}
DIGIT_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
               "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
ZERO_AFTER_DIGIT = {"oh", "o"}
YES_WORDS = {"yes", "yeah", "yep", "sure", "yup"}
NO_WORDS = {"no", "nope", "nah", "bye", "goodbye", "done", "nothing", "thanks"}
INTENT_WORDS = {
    "billing": {"billing", "bill", "bills"},
    "cancel": {"cancel", "cancellation", "cancelling", "canceling"},
    "hours": {"hours", "hour"},
    "agent": {"agent", "representative", "operator", "human", "person"},
}
DTMF_INTENTS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
INTENT_QUEUE = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

INTERRUPTIBLE = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _r(x):
    return round(float(x), 6)


def _tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def _validate(raw):
    """Return (event, None) or (None, code)."""
    if not isinstance(raw, str):
        return None, "bad_json"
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
        if "conf" in ev and ev["conf"] is not None:
            c = ev["conf"]
            if not _num(c) or c < 0 or c > 1:
                return None, "bad_field"
    if typ == "dtmf":
        d = ev.get("digit")
        if _num(d) and d == int(d) and 0 <= d <= 9:
            d = ev["digit"] = str(int(d))
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return None, "bad_field"
    if typ == "transfer" and ev.get("status") not in TRANSFER_STATUSES:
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

        self.connected = False
        self.finished = False
        self.outcome = None          # final or pre-decided outcome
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
        self.step_retries = 0
        self.wrong_pins = 0
        self.dtmf_buf = ""
        self.prompt = None           # (id, start, end)
        self.timer = None            # (deadline, kind, is_wait)
        self.transfer_target = None  # queue of the pending transfer
        self.fallback_used = False
        self.next_queue = None       # queue to call when transfer_notice ends

    # ---- primitives -------------------------------------------------
    def enter(self, step):
        if self.step != step:
            self.step = step
            self.step_retries = 0
            if not self.steps or self.steps[-1] != step:
                self.steps.append(step)

    def say(self, t, prompt, length=None):
        length = self.prompt_len if length is None else length
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = (prompt, t, t + length)
        return t + length

    def listen(self, t, prompt):
        end = self.say(t, prompt)
        self.timer = (end + self.no_input, "no_input", True)

    def hangup_action(self, t):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(t, "agent")

    def finish(self, t, by):
        self.finished = True
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.timer = None
        self.prompt = None

    def close(self, t, prompt, outcome):
        """Say a closing prompt, then hang up when it ends."""
        self.outcome = outcome
        self.step = "closing"
        end = self.say(t, prompt)
        self.timer = (end, "hangup", False)

    def start_transfer(self, t, queue):
        self.enter("transfer")
        self.next_queue = queue
        end = self.say(t, "transfer_notice")
        self.timer = (end, "transfer_go", False)

    def place_transfer(self, t, queue):
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.transfer_target = queue
        self.prompt = None
        self.timer = (t + self.transfer_timeout, "transfer_timeout", True)

    def transfer_result(self, t, status):
        queue = self.transfer_target
        self.transfer_target = None
        self.timer = None
        if status == "answered":
            self.transferred_to = queue
            self.outcome = "transferred"
            self.finish(t, None)
            return
        if queue != "front_desk" and not self.fallback_used:
            self.fallback_used = True
            self.place_transfer(t, "front_desk")
            return
        self.close(t, "transfer_failed", "transfer_failed")

    def greet(self, t):
        self.enter("verify")
        self.listen(t, "greet_verify")

    def retry(self, t):
        """Silence or no match: clear partial keys, leave anything_else for
        the menu, then re-prompt or hand off."""
        self.dtmf_buf = ""
        if self.step == "anything_else":
            self.enter("menu")
        self.no_match(t)

    def no_match(self, t):
        """Silence or unmatched input in verify/menu: re-prompt or hand off."""
        if self.step_retries >= self.max_retries:
            self.start_transfer(t, "front_desk")
            return
        self.step_retries += 1
        self.retries += 1
        self.listen(t, "retry_verify" if self.step == "verify" else "retry_menu")

    # ---- timers -----------------------------------------------------
    def advance(self, t):
        while self.timer and not self.finished:
            deadline, kind, is_wait = self.timer
            if deadline < t or (not is_wait and deadline <= t):
                self.timer = None
                self.fire(deadline, kind)
            else:
                break

    def fire(self, t, kind):
        if kind == "amd_timeout":
            self.amd = "unknown"
            self.greet(t)
        elif kind == "beep_timeout":
            self.play_voicemail(t)
        elif kind == "no_input":
            self.prompt = None
            if self.step == "verify" and self.dtmf_buf:
                self.pin_attempt(t, self.dtmf_buf)
            else:
                self.retry(t)
        elif kind == "transfer_go":
            self.place_transfer(t, self.next_queue)
        elif kind == "transfer_timeout":
            self.transfer_result(t, "no_answer")
        elif kind == "hangup":
            self.hangup_action(t)

    def play_voicemail(self, t):
        self.outcome = "voicemail_left"
        self.step = "closing"
        end = self.say(t, "voicemail", self.vm_len)
        self.timer = (end, "hangup", False)

    # ---- input handling ---------------------------------------------
    def in_prompt(self, t):
        return self.prompt is not None and self.prompt[1] <= t < self.prompt[2]

    def barge(self, t):
        """Input arrived; True if the agent is ready to take it."""
        if self.in_prompt(t):
            if self.prompt[0] not in INTERRUPTIBLE:
                return False
            self.interrupts.append({"t": _r(t), "prompt": self.prompt[0]})
            self.prompt = None
            return True
        return self.timer is not None and self.timer[1] == "no_input"

    def pin_attempt(self, t, digits):
        self.dtmf_buf = ""
        self.timer = None
        if digits == self.pin:
            self.verified = True
            self.enter("menu")
            self.listen(t, "menu")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.close(t, "goodbye", "verify_failed")
        else:
            self.retries += 1
            self.listen(t, "retry_verify")

    def route(self, t, intent):
        if intent == "hours":
            self.enter("anything_else")
            self.listen(t, "hours")
        else:
            self.start_transfer(t, INTENT_QUEUE[intent])

    def on_user(self, t, ev):
        text = ev["text"]
        conf = ev.get("conf")
        conf = 1.0 if conf is None else float(conf)
        toks = _tokens(text)
        confident = conf >= self.min_conf
        meaningful = bool(toks) and not all(w in FILLER for w in toks)
        if self.step == "detect":
            if confident and meaningful:
                self.amd = "human"
                self.greet(t)
            return
        if self.step not in ("verify", "menu", "anything_else"):
            return
        if not meaningful:
            return
        if not confident:
            if self.in_prompt(t):
                return
            if self.step == "verify" and self.dtmf_buf:
                return          # noise while keying: keep the digits
            if self.timer is not None and self.timer[1] == "no_input":
                self.timer = None
                self.retry(t)
            return
        if not self.barge(t):
            return
        self.timer = None
        if self.step == "verify":
            digits = self.spoken_digits(toks)
            if not digits:
                self.retry(t)
                return
            self.dtmf_buf += digits
            if len(self.dtmf_buf) >= len(self.pin):
                self.pin_attempt(t, self.dtmf_buf)
            else:
                self.timer = (t + self.no_input, "no_input", True)
            return
        intent = self.find_intent(toks)
        if intent:
            self.route(t, intent)
            return
        if self.step == "anything_else":
            if any(w in YES_WORDS for w in toks):
                self.enter("menu")
                self.listen(t, "menu")
                return
            if any(w in NO_WORDS for w in toks):
                self.close(t, "goodbye", "completed")
                return
        self.retry(t)

    def spoken_digits(self, toks):
        out = ""
        for w in toks:
            if w.isdigit():
                out += w
            elif w in DIGIT_WORDS:
                out += DIGIT_WORDS[w]
            elif w in ZERO_AFTER_DIGIT and (out or self.dtmf_buf):
                out += "0"
        return out

    @staticmethod
    def find_intent(toks):
        for w in toks:
            for intent, words in INTENT_WORDS.items():
                if w in words:
                    return intent
        return None

    def on_dtmf(self, t, digit):
        if self.step == "detect":
            self.amd = "human"
            self.greet(t)
            return
        if self.step not in ("verify", "menu", "anything_else"):
            return
        if not self.barge(t):
            return
        self.timer = None
        if self.step == "verify":
            if digit == "*":
                self.dtmf_buf = ""
            elif digit == "#":
                if self.dtmf_buf:
                    self.pin_attempt(t, self.dtmf_buf)
                    return
            else:
                self.dtmf_buf += digit
                if len(self.dtmf_buf) >= len(self.pin):
                    self.pin_attempt(t, self.dtmf_buf)
                    return
            self.timer = (t + self.no_input, "no_input", True)
            return
        intent = DTMF_INTENTS.get(digit)
        if intent:
            self.route(t, intent)
            return
        self.retry(t)

    def on_event(self, t, ev):
        typ = ev["type"]
        if typ == "connect":
            self.connected = True
            self.enter("detect")
            self.timer = (t + self.amd_timeout, "amd_timeout", True)
        elif typ == "amd":
            if self.step != "detect":
                return
            self.amd = ev["result"]
            self.timer = None
            if ev["result"] == "machine":
                self.enter("vm")
                if self.leave_voicemail:
                    self.timer = (t + self.beep_timeout, "beep_timeout", True)
                else:
                    self.outcome = "voicemail_skipped"
                    self.hangup_action(t)
            else:
                self.greet(t)
        elif typ == "beep":
            if self.step == "vm" and self.timer and self.timer[1] == "beep_timeout":
                self.timer = None
                self.play_voicemail(t)
        elif typ == "user":
            self.on_user(t, ev)
        elif typ == "dtmf":
            self.on_dtmf(t, ev["digit"])
        elif typ == "transfer":
            self.transfer_result(t, ev["status"])
        elif typ == "hangup":
            if (self.outcome is None or self.step != "closing"
                    or self.outcome == "voicemail_left"):
                self.outcome = "abandoned"
            self.finish(t, "caller")


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2,
             min_conf=0.6, prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0,
             pin="1234", leave_voicemail=True) -> dict:
    c = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf, prompt_len,
              vm_len, transfer_timeout, pin, leave_voicemail)
    ended = False
    end_t = None
    last_t = None
    try:
        items = lines.splitlines() if isinstance(lines, str) else list(lines or [])
    except TypeError:
        items = []
    for n, raw in enumerate(items, 1):
        if isinstance(raw, str):
            s = raw.strip().lstrip("\ufeff").strip()
            if not s or s.startswith("#"):
                continue
            raw = s
        ev, code = _validate(raw)
        if code:
            c.errors.append((n, code))
            continue
        if ended:
            c.errors.append((n, "after_end"))
            continue
        t = float(ev["t"])
        if last_t is not None and t < last_t:
            c.errors.append((n, "out_of_order"))
            continue
        typ = ev["type"]
        # Rejected lines must not move the clock, so classify before advancing.
        if not c.connected:
            if typ == "end":
                ended, end_t, last_t = True, t, t
            elif typ == "connect":
                last_t = t
                c.on_event(t, ev)
            else:
                c.errors.append((n, "before_connect"))
            continue
        if typ == "connect":
            c.errors.append((n, "dup_connect"))
            continue
        if typ == "transfer":
            # Whether a transfer is pending depends on timers up to t
            # (transfer_notice ending places it), so test on a copy.
            probe = copy.deepcopy(c)
            probe.advance(t)
            if probe.transfer_target is None:
                c.errors.append((n, "stray_transfer"))
                continue
            c = probe
        else:
            c.advance(t)
        last_t = t
        if typ == "end":
            ended, end_t = True, t
            continue
        if c.finished:
            continue
        c.on_event(t, ev)

    if not c.finished:
        if not c.connected:
            c.outcome = "no_answer"
        else:
            c.outcome = "incomplete"
        c.hung_up_by = None
        stop = end_t if ended else last_t
        c.ended_at = None if stop is None else _r(stop)

    return {
        "outcome": c.outcome,
        "ended_at": c.ended_at,
        "hung_up_by": c.hung_up_by,
        "amd": c.amd,
        "verified": c.verified,
        "transferred_to": c.transferred_to,
        "steps": list(c.steps),
        "actions": c.actions,
        "interrupts": c.interrupts,
        "retries": c.retries,
        "errors": c.errors,
    }


def _fmt_t(x):
    return "-" if x is None else "%.3f" % x


def summary(result: dict) -> str:
    r = result or {}
    outcome = r.get("outcome") or "-"
    head = "outcome: %s" % outcome
    if outcome == "transferred" and r.get("transferred_to"):
        head += " -> %s" % r["transferred_to"]
    errors = r.get("errors") or []
    lines = [
        "CALL SUMMARY",
        head,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            r.get("amd") or "-", "yes" if r.get("verified") else "no",
            r.get("retries") or 0, len(r.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"),
    ]
    acts = r.get("actions") or []
    w = max([6] + [len("%.3f" % a.get("t", 0.0)) for a in acts])
    lines.append("%*s  %-8s  %s" % (w, "t", "action", "detail"))
    for a in acts:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        lines.append(("%*.3f  %-8s  %s" % (w, a.get("t", 0.0), do, detail)).rstrip())
    if errors:
        lines.append("errors:")
        for ln, code in errors:
            lines.append("  line %d: %s" % (ln, code))
    return "\n".join(lines)
