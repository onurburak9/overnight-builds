"""Replay one outbound voice-agent call from its JSON Lines event log.

Standard library only. ``run_call`` never raises on a messy log: bad lines are
recorded as ``(line_number, code)`` in ``errors`` and skipped.

Timing model (decisions the brief leaves open):
- Line numbers count every line from 1, blank and comment lines included.
- The agent's own timers (AMD wait, beep wait, end of a prompt, silence,
  transfer wait, end of the voicemail) fire before a log event only when
  their deadline is strictly earlier, so an event exactly at a deadline wins
  ("up to"). At ``end`` every timer due at or before the end time fires.
  A log with no ``end`` line is treated as ending at its last accepted event.
- A caller can talk over (barge in on) greet_verify, retry_verify, menu,
  retry_menu and hours, strictly inside the prompt. Fillers ("uh", "ok"...)
  are ignored everywhere; speech below ``min_conf`` is ignored during a prompt
  and counts as a no-match after it. Keys also barge in.
- Silence is ``no_input`` seconds after a listening prompt ends (or after the
  last key of a partly keyed PIN). A partial keyed PIN at silence, or a
  ``#`` with fewer digits, counts as a wrong PIN.
- Wrong PINs are counted apart from no-input/no-match retries; the retry
  counter is per step and ``retries`` is the call total.
- After ``hours`` the agent listens for "anything else": no -> goodbye
  (completed), yes -> menu, a menu choice -> that choice; silence or no match
  re-prompts (retry_menu) like any other listening prompt.
- Any failed transfer, including one to ``front_desk``, gets one more try at
  ``front_desk`` before the agent gives up.
"""

import json
import math
import re

KNOWN_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}
DTMF_DIGITS = set("0123456789*#")

FILLER_WORDS = {"uh", "um", "uhm", "umm", "uhh", "er", "erm", "ah", "hmm", "hm",
                "mm", "mhm", "huh", "ok", "okay"}

INTENT_WORDS = {
    "billing": {"billing", "bill", "bills", "payment", "payments", "pay", "invoice"},
    "cancel": {"cancel", "cancellation", "canceling", "cancelling", "unsubscribe"},
    "hours": {"hours", "hour", "open", "opening", "close", "closing"},
    "agent": {"agent", "representative", "operator", "person", "human", "someone"},
}
DTMF_INTENTS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
INTENT_QUEUE = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "menu", "please"}
NO_WORDS = {"no", "nope", "nothing", "nah", "bye", "goodbye", "done", "thanks"}
NO_PHRASES = ("that's all", "thats all", "that is all", "all set", "no thanks", "no thank you")

NUMBER_WORDS = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3",
                "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
                "nine": "9"}

LISTENING_PROMPTS = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _r(x):
    return round(float(x), 6)


def _tokens(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _validate(obj):
    """Return an error code for a parsed line, or None if it is well formed."""
    if not isinstance(obj, dict):
        return "bad_json"
    t = obj.get("t")
    if not _is_number(t) or not math.isfinite(t) or t < 0:
        return "bad_t"
    typ = obj.get("type")
    if not isinstance(typ, str) or typ not in KNOWN_TYPES:
        return "bad_type"
    if typ == "amd":
        if obj.get("result") not in AMD_RESULTS:
            return "bad_field"
    elif typ == "user":
        if not isinstance(obj.get("text"), str):
            return "bad_field"
        conf = obj.get("conf")
        if conf is not None:
            if not _is_number(conf) or not math.isfinite(conf) or conf < 0 or conf > 1:
                return "bad_field"
    elif typ == "dtmf":
        d = obj.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return "bad_field"
    elif typ == "transfer":
        if obj.get("status") not in TRANSFER_STATUSES:
            return "bad_field"
    return None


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
        self.pin_len = len(self.pin) or 4
        self.leave_voicemail = bool(leave_voicemail)

        self.connected = False
        self.state = "idle"
        self.step = None
        self.timer = None            # (deadline, kind)
        self.prompt = None
        self.prompt_start = None
        self.prompt_until = None
        self.step_retries = 0
        self.wrong_pins = 0
        self.dtmf_buf = ""
        self.target = None
        self.fallback_used = False
        self.closing_outcome = None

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

    # ---- helpers -------------------------------------------------------
    def done(self):
        return self.state == "done"

    def enter_step(self, name):
        if name != self.step:
            self.steps.append(name)
            self.step = name
            self.step_retries = 0

    def say(self, t, prompt):
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_start = t
        self.prompt_until = t + self.prompt_len

    def listen(self, t, prompt):
        self.say(t, prompt)
        self.state = "listen"
        self.timer = (t + self.prompt_len + self.no_input, "silence")

    def close(self, t, prompt, outcome):
        self.say(t, prompt)
        self.state = "closing"
        self.closing_outcome = outcome
        self.timer = (t + self.prompt_len, "closing_end")

    def hangup_action(self, t):
        self.actions.append({"t": _r(t), "do": "hangup"})

    def finish(self, outcome, t, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.state = "done"
        self.timer = None

    def playing(self, t):
        return (self.prompt in LISTENING_PROMPTS and self.prompt_start is not None
                and self.prompt_start < t < self.prompt_until)

    def interrupt(self, t):
        self.interrupts.append({"t": _r(t), "prompt": self.prompt})
        self.prompt_until = t

    # ---- timers --------------------------------------------------------
    def advance(self, t, inclusive=False):
        while self.timer is not None and (self.timer[0] < t or (inclusive and self.timer[0] <= t)):
            deadline, kind = self.timer
            self.timer = None
            self.fire(deadline, kind)

    def fire(self, t, kind):
        if kind == "amd_timeout":
            self.amd = "unknown"
            self.start_human(t)
        elif kind == "beep_timeout":
            self.start_voicemail(t)
        elif kind == "vm_end":
            self.hangup_action(t)
            self.finish("voicemail_left", t, "agent")
        elif kind == "silence":
            if self.step == "verify" and self.dtmf_buf:
                self.check_pin(t, self.dtmf_buf)
            else:
                self.fail(t)
        elif kind == "notice_end":
            self.do_transfer(t, self.target)
        elif kind == "transfer_timeout":
            self.transfer_result(t, "no_answer")
        elif kind == "closing_end":
            self.hangup_action(t)
            self.finish(self.closing_outcome, t, "agent")

    # ---- flow ----------------------------------------------------------
    def connect(self, t):
        self.connected = True
        self.state = "detect"
        self.enter_step("detect")
        self.timer = (t + self.amd_timeout, "amd_timeout")

    def start_human(self, t):
        self.enter_step("verify")
        self.dtmf_buf = ""
        self.listen(t, "greet_verify")

    def start_voicemail(self, t):
        self.say(t, "voicemail")
        self.state = "vm_play"
        self.timer = (t + self.vm_len, "vm_end")

    def on_amd(self, t, result):
        if self.state != "detect":
            return
        self.timer = None
        self.amd = result
        if result == "machine":
            self.enter_step("vm")
            if not self.leave_voicemail:
                self.hangup_action(t)
                self.finish("voicemail_skipped", t, "agent")
            else:
                self.state = "beep_wait"
                self.timer = (t + self.beep_timeout, "beep_timeout")
        else:
            self.start_human(t)

    def on_beep(self, t):
        if self.state == "beep_wait":
            self.timer = None
            self.start_voicemail(t)

    def fail(self, t):
        """Silence or no match in a listening step."""
        if self.step_retries >= self.max_retries:
            self.handoff(t, "front_desk")
            return
        if self.step == "verify":
            self.step_retries += 1
            self.retries += 1
            self.listen(t, "retry_verify")
        else:
            if self.step == "anything_else":
                self.enter_step("menu")
            self.step_retries += 1
            self.retries += 1
            self.listen(t, "retry_menu")

    def handoff(self, t, queue):
        self.enter_step("transfer")
        self.target = queue
        self.fallback_used = False
        self.say(t, "transfer_notice")
        self.state = "notice"
        self.timer = (t + self.prompt_len, "notice_end")

    def do_transfer(self, t, queue):
        self.target = queue
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.state = "transferring"
        self.timer = (t + self.transfer_timeout, "transfer_timeout")

    def transfer_result(self, t, status):
        self.timer = None
        if status == "answered":
            self.transferred_to = self.target
            self.finish("transferred", t, None)
        elif not self.fallback_used:
            self.fallback_used = True
            self.do_transfer(t, "front_desk")
        else:
            self.close(t, "transfer_failed", "transfer_failed")

    def check_pin(self, t, digits):
        self.dtmf_buf = ""
        if digits == self.pin:
            self.verified = True
            self.enter_step("menu")
            self.listen(t, "menu")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.close(t, "goodbye", "verify_failed")
        else:
            self.listen(t, "retry_verify")

    def choose(self, t, intent):
        if intent == "hours":
            self.enter_step("anything_else")
            self.listen(t, "hours")
        else:
            self.handoff(t, INTENT_QUEUE[intent])

    def on_user(self, t, text, conf):
        if self.state == "detect":
            self.timer = None
            self.amd = "human"
            self.start_human(t)
            return
        if self.state != "listen":
            return
        toks = _tokens(text)
        if not toks or all(w in FILLER_WORDS for w in toks):
            return
        low = conf is not None and conf < self.min_conf
        if self.playing(t):
            if low:
                return
            self.interrupt(t)
        if low:
            self.fail(t)
            return
        if self.step == "verify":
            self.dtmf_buf = ""
            digits = ""
            for w in toks:
                if w.isdigit():
                    digits += w
                elif w in NUMBER_WORDS:
                    digits += NUMBER_WORDS[w]
            if not digits:
                self.fail(t)
            else:
                self.check_pin(t, digits)
            return
        intent = _find_intent(toks)
        if intent is not None:
            self.choose(t, intent)
            return
        if self.step == "anything_else":
            norm = " ".join(toks)
            if any(p in norm for p in NO_PHRASES) or any(w in NO_WORDS for w in toks):
                self.close(t, "goodbye", "completed")
                return
            if any(w in YES_WORDS for w in toks):
                self.enter_step("menu")
                self.listen(t, "menu")
                return
        self.fail(t)

    def on_dtmf(self, t, digit):
        if self.state != "listen":
            return
        if self.playing(t):
            self.interrupt(t)
        if self.step == "verify":
            if digit == "*":
                self.dtmf_buf = ""
                self.timer = (t + self.no_input, "silence")
            elif digit == "#":
                if self.dtmf_buf:
                    self.check_pin(t, self.dtmf_buf)
                else:
                    self.fail(t)
            else:
                self.dtmf_buf += digit
                if len(self.dtmf_buf) >= self.pin_len:
                    self.check_pin(t, self.dtmf_buf)
                else:
                    self.timer = (t + self.no_input, "silence")
            return
        intent = DTMF_INTENTS.get(digit)
        if intent is None:
            self.fail(t)
        else:
            self.choose(t, intent)

    def on_hangup(self, t):
        if self.done():
            return
        if self.state == "closing":
            self.finish(self.closing_outcome, t, "caller")
        else:
            self.finish("abandoned", t, "caller")

    def on_end(self, t):
        self.advance(t, inclusive=True)
        if not self.done():
            self.finish("incomplete" if self.connected else "no_answer", t, None)

    def result(self, errors):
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
            "errors": list(errors),
        }


def _find_intent(toks):
    for w in toks:
        for intent, words in INTENT_WORDS.items():
            if w in words:
                return intent
    return None


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    errors = []
    last_t = None
    ended = False

    if lines is None:
        lines = []
    if isinstance(lines, str):
        lines = lines.splitlines()

    for idx, raw in enumerate(lines):
        n = idx + 1
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", "replace")
            if not isinstance(raw, str):
                errors.append((n, "bad_json"))
                continue
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            try:
                obj = json.loads(s)
            except (ValueError, RecursionError):
                errors.append((n, "bad_json"))
                continue
            code = _validate(obj)
            if code:
                errors.append((n, code))
                continue
            t = float(obj["t"])
            typ = obj["type"]
            if ended:
                errors.append((n, "after_end"))
                continue
            if last_t is not None and t < last_t:
                errors.append((n, "out_of_order"))
                continue
            if not call.connected and typ not in ("connect", "end"):
                errors.append((n, "before_connect"))
                continue
            if typ == "connect" and call.connected:
                errors.append((n, "dup_connect"))
                continue

            if typ == "end":
                last_t = t
                ended = True
                call.on_end(t)
                continue

            call.advance(t)
            if typ == "transfer" and call.state != "transferring":
                errors.append((n, "stray_transfer"))
                continue
            last_t = t

            if typ == "connect":
                call.connect(t)
            elif call.done():
                continue
            elif typ == "amd":
                call.on_amd(t, obj["result"])
            elif typ == "beep":
                call.on_beep(t)
            elif typ == "user":
                call.on_user(t, obj["text"], obj.get("conf"))
            elif typ == "dtmf":
                call.on_dtmf(t, obj["digit"])
            elif typ == "transfer":
                call.transfer_result(t, obj["status"])
            elif typ == "hangup":
                call.on_hangup(t)
        except Exception:  # never crash on a messy log
            errors.append((n, "bad_field"))

    if not ended:
        if call.connected:
            call.on_end(last_t if last_t is not None else 0.0)
        else:
            call.outcome = "no_answer"
            call.ended_at = _r(last_t) if last_t is not None else None
            call.state = "done"
    return call.result(errors)


def _fmt_t(x):
    if x is None:
        return "-"
    try:
        return "%.3f" % float(x)
    except (TypeError, ValueError):
        return str(x)


def summary(result: dict) -> str:
    r = result or {}
    outcome = r.get("outcome")
    line = "outcome: %s" % (outcome if outcome is not None else "-")
    if r.get("transferred_to"):
        line += " -> %s" % r["transferred_to"]
    amd = r.get("amd")
    interrupts = r.get("interrupts") or []
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        line,
        "amd: %s  verified: %s  retries: %s  interrupts: %d  errors: %d" % (
            amd if amd is not None else "-",
            "yes" if r.get("verified") else "no",
            r.get("retries", 0) or 0,
            len(interrupts) if isinstance(interrupts, (list, tuple)) else int(interrupts),
            len(errors),
        ),
        "ended: %s  by: %s" % (_fmt_t(r.get("ended_at")),
                               r.get("hung_up_by") if r.get("hung_up_by") is not None else "-"),
        "%6s  %-8s  %s" % ("t", "action", "detail"),
    ]
    for a in r.get("actions") or []:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        t = a.get("t")
        ts = ("%6.3f" % float(t)) if _is_number(t) else "%6s" % _fmt_t(t)
        out.append(("%s  %-8s  %s" % (ts, do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for e in errors:
            try:
                ln, code = e[0], e[1]
            except (TypeError, IndexError, KeyError):
                ln, code = "?", e
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
