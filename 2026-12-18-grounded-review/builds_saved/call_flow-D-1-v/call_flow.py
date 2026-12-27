"""Replay one outbound voice-agent call from its JSON Lines event log.

Decisions taken where the brief is silent (see the README-style notes below):

* Timing: the agent's timers (AMD, beep, no-input, transfer notice, transfer
  timeout) fire before an event that comes strictly later than their deadline.
  An event exactly at a deadline wins the tie (it arrived "in time").  At an
  ``end`` event every timer due at or before its time fires first.
* Terminal prompts (``goodbye``, ``voicemail``, ``transfer_failed``) decide the
  outcome when they start; the agent's ``hangup`` follows when the prompt ends
  (``prompt_len``, or ``vm_len`` for the voicemail).
* A prompt plays from its start ``s`` to ``s + length``.  Input during that
  window barges in (recorded as an interrupt) unless it is a filler
  ("uh", "ok", ...) or speech with ``conf < min_conf``; such input is ignored.
  After the prompt, fillers are still ignored, and low-confidence speech counts
  as a no-match.  DTMF always counts and can barge in.
"""

import json
import math
import re

KNOWN_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}
DTMF_DIGITS = set("0123456789*#")

FILLERS = {"uh", "um", "umm", "uhm", "uhh", "er", "erm", "ah", "hmm", "mm", "mhm",
           "ok", "okay"}
NUMBER_WORDS = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3",
                "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
                "nine": "9"}
OPTION_WORDS = [
    ("billing", {"billing", "bill", "bills", "invoice", "payment", "payments", "pay"}),
    ("cancel", {"cancel", "cancellation", "cancelling", "canceling"}),
    ("hours", {"hours", "hour", "open", "opening"}),
    ("agent", {"agent", "representative", "person", "human", "operator", "someone"}),
]
DTMF_OPTIONS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
OPTION_QUEUE = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "menu", "else", "another", "more"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done", "all"}
WRONG_PIN_LIMIT = 3
FALLBACK_QUEUE = "front_desk"


def _num(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # an int too large for a float
        return False


def _r(x):
    return round(x, 6)


def _tokens(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _validate(obj):
    """Return an error code for a parsed line, or None if it is well formed."""
    if not isinstance(obj, dict):
        return "bad_json"
    t = obj.get("t")
    if not _num(t) or t < 0:
        return "bad_t"
    typ = obj.get("type")
    if not isinstance(typ, str) or typ not in KNOWN_TYPES:
        return "bad_type"
    if typ == "amd":
        r = obj.get("result")
        if not isinstance(r, str) or r not in AMD_RESULTS:
            return "bad_field"
    elif typ == "user":
        if not isinstance(obj.get("text"), str):
            return "bad_field"
        if "conf" in obj:
            c = obj["conf"]
            if not _num(c) or c < 0 or c > 1:
                return "bad_field"
    elif typ == "dtmf":
        d = obj.get("digit")
        if not isinstance(d, str) or d not in DTMF_DIGITS or len(d) != 1:
            return "bad_field"
    elif typ == "transfer":
        st = obj.get("status")
        if not isinstance(st, str) or st not in TRANSFER_STATUSES:
            return "bad_field"
    return None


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
        self.connected = False
        self.finished = False
        self.step = None
        # current prompt: (id, start, end, waits_for_input)
        self.prompt = None
        self.timers = {}          # name -> (deadline, callback)
        self.step_retries = 0
        self.wrong_pins = 0
        self.digits = ""
        self.transfer_queue = None
        self.tried_fallback = False

    # ---- bookkeeping -------------------------------------------------
    def enter(self, step):
        self.step = step
        if not self.steps or self.steps[-1] != step:
            self.steps.append(step)

    def say(self, t, prompt, length=None):
        length = self.p["prompt_len"] if length is None else length
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = (prompt, t, _r(t + length))
        return _r(t + length)

    def finish(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.finished = True
        self.timers.clear()
        self.prompt = None

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(t, outcome, "agent")

    def set_timer(self, name, deadline, cb):
        self.timers[name] = (_r(deadline), cb)

    def fire_timers(self, t, inclusive):
        while not self.finished and self.timers:
            name, (dl, cb) = min(self.timers.items(), key=lambda kv: kv[1][0])
            if dl < t or (inclusive and dl <= t):
                del self.timers[name]
                cb(dl)
            else:
                break

    # ---- prompts that wait for input ---------------------------------
    def ask(self, t, prompt):
        end = self.say(t, prompt)
        self.timers.pop("input", None)
        self.set_timer("input", end + self.p["no_input"], self.on_silence)

    def during_prompt(self, t):
        return self.prompt is not None and self.prompt[1] <= t < self.prompt[2]

    # ---- terminal prompts --------------------------------------------
    def goodbye(self, t, outcome):
        self.timers.clear()
        end = self.say(t, "goodbye")
        self.agent_hangup(end, outcome)

    # ---- detection ----------------------------------------------------
    def on_connect(self, t):
        self.connected = True
        self.enter("detect")
        self.set_timer("amd", t + self.p["amd_timeout"], self.on_amd_timeout)

    def on_amd_timeout(self, t):
        self.amd = "unknown"
        self.start_human(t)

    def on_amd(self, t, result):
        if self.step != "detect":
            return
        self.timers.pop("amd", None)
        self.amd = result
        if result == "machine":
            self.enter("vm")
            if not self.p["leave_voicemail"]:
                self.agent_hangup(t, "voicemail_skipped")
                return
            self.set_timer("beep", t + self.p["beep_timeout"], self.leave_vm)
        else:
            self.start_human(t)

    def leave_vm(self, t):
        self.timers.clear()
        end = self.say(t, "voicemail", self.p["vm_len"])
        self.agent_hangup(end, "voicemail_left")

    def on_beep(self, t):
        if self.step == "vm" and "beep" in self.timers:
            self.leave_vm(t)

    def start_human(self, t):
        self.timers.pop("amd", None)
        self.enter("verify")
        self.digits = ""
        self.step_retries = 0
        self.ask(t, "greet_verify")

    # ---- generic retry ------------------------------------------------
    def retry(self, t):
        """No input or no match in an input step."""
        if self.step_retries >= self.p["max_retries"]:
            self.start_transfer(t, FALLBACK_QUEUE)
            return
        self.step_retries += 1
        self.retries += 1
        self.ask(t, "retry_verify" if self.step == "verify" else "retry_menu")

    def on_silence(self, t):
        if self.step == "verify" and self.digits:
            self.digits = ""
            self.wrong_pin(t)
        elif self.step == "anything_else":
            self.goodbye(t, "completed")
        else:
            self.retry(t)

    # ---- verification -------------------------------------------------
    def check_pin(self, t, digits):
        self.digits = ""
        if digits == self.p["pin"]:
            self.verified = True
            self.open_menu(t)
        else:
            self.wrong_pin(t)

    def wrong_pin(self, t):
        self.wrong_pins += 1
        if self.wrong_pins >= WRONG_PIN_LIMIT:
            self.goodbye(t, "verify_failed")
            return
        self.retries += 1
        self.ask(t, "retry_verify")

    def verify_speech(self, t, text):
        self.digits = ""
        digits = ""
        for tok in _tokens(text):
            if tok in NUMBER_WORDS:
                digits += NUMBER_WORDS[tok]
            else:
                digits += "".join(ch for ch in tok if ch.isdigit())
        if not digits:
            self.retry(t)
        else:
            self.check_pin(t, digits)

    def verify_dtmf(self, t, d):
        if d in "*#":
            if self.digits:
                self.check_pin(t, self.digits)
            else:
                self.retry(t)
            return
        self.digits += d
        if len(self.digits) >= max(1, len(self.p["pin"])):
            self.check_pin(t, self.digits)
        else:
            self.timers.pop("input", None)
            self.set_timer("input", t + self.p["no_input"], self.on_silence)

    # ---- menu -----------------------------------------------------------
    def open_menu(self, t):
        self.enter("menu")
        self.step_retries = 0
        self.ask(t, "menu")

    def choose(self, t, option):
        if option == "hours":
            self.enter("anything_else")
            self.step_retries = 0
            self.ask(t, "hours")
        else:
            self.start_transfer(t, OPTION_QUEUE[option])

    def speech_option(self, text):
        toks = _tokens(text)
        best = None
        for i, tok in enumerate(toks):
            for opt, words in OPTION_WORDS:
                if tok in words:
                    if best is None or i < best[0]:
                        best = (i, opt)
        if best:
            return best[1]
        digits = [NUMBER_WORDS.get(tok, tok) for tok in toks]
        digits = [d for d in digits if d in DTMF_OPTIONS]
        if len(digits) == 1 and len(toks) <= 2:
            return DTMF_OPTIONS[digits[0]]
        return None

    def menu_speech(self, t, text):
        opt = self.speech_option(text)
        if opt:
            self.choose(t, opt)
        else:
            self.retry(t)

    def anything_else_speech(self, t, text):
        opt = self.speech_option(text)
        if opt:
            self.choose(t, opt)
            return
        toks = set(_tokens(text))
        if toks & NO_WORDS:
            self.goodbye(t, "completed")
        elif toks & YES_WORDS:
            self.open_menu(t)
        else:
            self.enter("menu")
            self.step_retries = 0
            self.retry(t)

    def menu_dtmf(self, t, d):
        if d in DTMF_OPTIONS:
            self.choose(t, DTMF_OPTIONS[d])
        elif self.step == "anything_else":
            self.enter("menu")
            self.step_retries = 0
            self.retry(t)
        else:
            self.retry(t)

    # ---- transfer -------------------------------------------------------
    def start_transfer(self, t, queue):
        self.timers.clear()
        self.enter("transfer")
        end = self.say(t, "transfer_notice")
        self.transfer_queue = None
        self.set_timer("notice", end, lambda dl: self.do_transfer(dl, queue))

    def do_transfer(self, t, queue):
        self.prompt = None
        self.transfer_queue = queue
        if queue == FALLBACK_QUEUE:
            self.tried_fallback = True
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.set_timer("transfer", t + self.p["transfer_timeout"],
                       lambda dl: self.transfer_result(dl, "no_answer"))

    def transfer_result(self, t, status):
        self.timers.pop("transfer", None)
        queue = self.transfer_queue
        self.transfer_queue = None
        if status == "answered":
            self.transferred_to = queue
            self.finish(t, "transferred", None)
        elif not self.tried_fallback:
            self.do_transfer(t, FALLBACK_QUEUE)
        else:
            end = self.say(t, "transfer_failed")
            self.agent_hangup(end, "transfer_failed")

    # ---- input dispatch -------------------------------------------------
    def on_user(self, t, text, conf):
        if self.step == "detect":
            self.amd = "human"
            self.start_human(t)
            return
        if self.step not in ("verify", "menu", "anything_else"):
            return
        weak = (not _tokens(text) or all(tok in FILLERS for tok in _tokens(text)))
        low = conf is not None and conf < self.p["min_conf"]
        if self.during_prompt(t):
            if weak or low:
                return
            self.interrupts.append({"t": _r(t), "prompt": self.prompt[0]})
        elif weak:
            return
        self.prompt = None
        self.timers.pop("input", None)
        if low:
            if self.step == "anything_else":
                self.enter("menu")
                self.step_retries = 0
            self.retry(t)
        elif self.step == "verify":
            self.verify_speech(t, text)
        elif self.step == "menu":
            self.menu_speech(t, text)
        else:
            self.anything_else_speech(t, text)

    def on_dtmf(self, t, d):
        if self.step == "detect":
            self.amd = "human"
            self.start_human(t)
            return
        if self.step not in ("verify", "menu", "anything_else"):
            return
        if self.during_prompt(t):
            self.interrupts.append({"t": _r(t), "prompt": self.prompt[0]})
        self.prompt = None
        self.timers.pop("input", None)
        if self.step == "verify":
            self.verify_dtmf(t, d)
        else:
            self.menu_dtmf(t, d)

    def result(self, errors):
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
    params = dict(amd_timeout=amd_timeout, beep_timeout=beep_timeout, no_input=no_input,
                  max_retries=max_retries, min_conf=min_conf, prompt_len=prompt_len,
                  vm_len=vm_len, transfer_timeout=transfer_timeout, pin=str(pin),
                  leave_voicemail=leave_voicemail)
    call = _Call(params)
    errors = []
    last_t = None
    ended = False
    end_t = None

    for idx, raw in enumerate(lines or []):
        n = idx + 1
        if not isinstance(raw, str):
            try:
                raw = raw.decode("utf-8")
            except Exception:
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
        t = obj["t"]
        typ = obj["type"]
        if ended:
            errors.append((n, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((n, "out_of_order"))
            continue
        if typ != "end":
            if not call.connected and typ != "connect":
                errors.append((n, "before_connect"))
                continue
            if typ == "connect" and call.connected:
                errors.append((n, "dup_connect"))
                continue
        if typ == "transfer":
            call.fire_timers(t, inclusive=False)
            if call.finished or call.transfer_queue is None:
                errors.append((n, "stray_transfer"))
                continue
        last_t = t

        if typ == "end":
            ended = True
            end_t = t
            call.fire_timers(t, inclusive=True)
            continue
        call.fire_timers(t, inclusive=False)
        if call.finished:
            continue
        if typ == "connect":
            call.on_connect(t)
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
            call.finish(t, "abandoned", "caller")

    if not call.finished:
        stop = end_t if ended else last_t
        call.outcome = "incomplete" if call.connected else "no_answer"
        call.ended_at = None if stop is None else _r(stop)
        call.hung_up_by = None
    return call.result(errors)


def _fmt_t(x):
    return "-" if x is None else "%.3f" % x


def summary(result: dict) -> str:
    outcome = result.get("outcome")
    head = "outcome: %s" % outcome
    if result.get("transferred_to"):
        head += " -> %s" % result["transferred_to"]
    errors = result.get("errors") or []
    lines = [
        "CALL SUMMARY",
        head,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            result.get("amd") or "-",
            "yes" if result.get("verified") else "no",
            result.get("retries") or 0,
            len(result.get("interrupts") or []),
            len(errors)),
        "ended: %s  by: %s" % (_fmt_t(result.get("ended_at")), result.get("hung_up_by") or "-"),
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
        lines.append(("%6.3f  %s  %s" % (a.get("t", 0.0), do.ljust(8), detail)).rstrip())
    if errors:
        lines.append("errors:")
        for n, code in errors:
            lines.append("  line %d: %s" % (n, code))
    return "\n".join(lines)
