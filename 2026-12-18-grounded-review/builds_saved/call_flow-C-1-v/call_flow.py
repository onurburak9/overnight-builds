"""Replay one outbound voice-agent call from its JSON Lines event log.

Decisions taken where the brief is silent (see the README-style notes below):

* Timing: the agent's timers (AMD, beep, no-input, transfer notice, transfer
  timeout) fire before an event that comes strictly later than their deadline.
  An event exactly at a deadline wins the tie (it arrived "in time").  At an
  ``end`` event every timer due at or before its time fires first.
* Terminal prompts (``goodbye``, ``voicemail``, ``transfer_failed``) decide the
  outcome when they start; the agent's ``hangup`` is a timer at the prompt's
  end (``prompt_len``, or ``vm_len`` for the voicemail).  A caller ``hangup``
  before then ends the call at its own time, ``hung_up_by: caller``, keeping
  the decided outcome.  If the log stops first, the decided outcome stands,
  ``ended_at`` is the log's last time and ``hung_up_by`` is None.
* A transfer status at exactly the end of ``transfer_notice`` belongs to the
  transfer that starts at that instant.
* A line that is rejected (any error code) has no effect on the call.
* Re-prompts in a step (silence, no match, wrong PIN) share one counter; after
  ``max_retries`` of them the next failure hands off to ``front_desk``.  The
  third wrong PIN still ends the call first.
* A prompt plays from its start ``s`` to ``s + length``.  Input during that
  window barges in (recorded as an interrupt) unless it is a filler
  ("uh", "ok", ...) or speech with ``conf < min_conf``; such input is ignored.
  After the prompt, fillers are still ignored, and low-confidence speech counts
  as a no-match.  DTMF always counts and can barge in.
"""

import copy
import json
import math
import re

KNOWN_TYPES = {"connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end"}
AMD_RESULTS = {"human", "machine", "unknown"}
TRANSFER_STATUSES = {"answered", "busy", "no_answer", "failed"}
DTMF_DIGITS = set("0123456789*#")

FILLERS = {"uh", "um", "umm", "uhm", "uhh", "er", "erm", "ah", "hmm", "hm", "mm", "mmm",
           "mhm", "mmhmm", "uhhuh", "ok", "okay"}
# Backchannels do not barge in while a prompt plays, but count once it is over.
BACKCHANNELS = {"yeah", "yep", "right", "alright", "huh", "sure"}
NEGATIONS = {"not", "don't", "dont", "never", "without", "doesn't", "didn't", "isn't"}
CLAUSE_BREAKS = {"but", "just", "actually", "instead", "rather"}
OPTION_CUES = {"option", "press", "number", "choice", "pressing"}
NUMBER_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3",
                "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
                "nine": "9"}
OPTION_WORDS = [
    ("billing", {"billing", "bill", "bills", "invoice", "payment", "payments", "pay"}),
    ("cancel", {"cancel", "cancellation", "cancelling", "canceling"}),
    ("hours", {"hours", "hour", "open", "opening"}),  # "open a/an/new..." excluded below
    ("agent", {"agent", "representative", "person", "human", "operator", "someone"}),
]
DTMF_OPTIONS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
OPTION_QUEUE = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "menu", "another", "more"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done", "all"}
WRONG_PIN_LIMIT = 3
FALLBACK_QUEUE = "front_desk"


def _num(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:          # int too large for a float
        return False


def _r(x):
    return round(float(x), 6)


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
        if obj.get("result") not in AMD_RESULTS:
            return "bad_field"
    elif typ == "user":
        if not isinstance(obj.get("text"), str):
            return "bad_field"
        c = obj.get("conf")
        if c is not None and (not _num(c) or c < 0 or c > 1):
            return "bad_field"
    elif typ == "dtmf":
        d = obj.get("digit")
        if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 9:
            d = obj["digit"] = str(d)
        if not isinstance(d, str) or d not in DTMF_DIGITS or len(d) != 1:
            return "bad_field"
    elif typ == "transfer":
        if obj.get("status") not in TRANSFER_STATUSES:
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
        self.closing = None       # outcome decided by a terminal prompt in progress
        self.step = None
        # current prompt: (id, start, end)
        self.prompt = None
        # name -> (deadline, method name, args); plain data so the call can be deep-copied
        self.timers = {}
        self.step_retries = 0
        self.wrong_pins = 0
        self.digits = ""
        self.transfer_queue = None
        self.tried_fallback = False
        self.early_beep = False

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

    def set_timer(self, name, deadline, method, *args):
        self.timers[name] = (_r(deadline), method, args)

    def fire_timers(self, t, inclusive, inclusive_names=()):
        """Fire due timers in deadline order.

        A timer is due if its deadline is before ``t``; at ``t`` itself only if
        ``inclusive`` or its name is in ``inclusive_names``."""
        while not self.finished and self.timers:
            due = [(dl, name) for name, (dl, _m, _a) in self.timers.items()
                   if dl < t or (dl <= t and (inclusive or name in inclusive_names))]
            if not due:
                break
            dl, name = min(due)
            _dl, method, args = self.timers.pop(name)
            getattr(self, method)(dl, *args)

    # ---- prompts that wait for input ---------------------------------
    def ask(self, t, prompt):
        end = self.say(t, prompt)
        self.set_timer("input", end + self.p["no_input"], "on_silence")

    def during_prompt(self, t):
        return self.prompt is not None and self.prompt[1] <= t < self.prompt[2]

    # ---- terminal prompts --------------------------------------------
    def close(self, t, prompt, outcome, length=None):
        self.timers.clear()
        end = self.say(t, prompt, length)
        self.closing = outcome
        self.set_timer("hangup", end, "agent_hangup", outcome)

    def goodbye(self, t, outcome):
        self.close(t, "goodbye", outcome)

    # ---- detection ----------------------------------------------------
    def on_connect(self, t):
        self.connected = True
        self.enter("detect")
        self.set_timer("amd", t + self.p["amd_timeout"], "on_amd_timeout")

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
            if self.early_beep:          # the beep came before the AMD verdict
                self.leave_vm(t)
                return
            self.set_timer("beep", t + self.p["beep_timeout"], "leave_vm")
        else:
            self.start_human(t)

    def leave_vm(self, t):
        self.close(t, "voicemail", "voicemail_left", self.p["vm_len"])

    def on_beep(self, t):
        if self.step == "detect":
            self.early_beep = True
        elif self.step == "vm" and "beep" in self.timers:
            self.leave_vm(t)

    def start_human(self, t):
        self.timers.pop("amd", None)
        self.enter("verify")
        self.digits = ""
        self.step_retries = 0
        self.ask(t, "greet_verify")

    # ---- generic retry ------------------------------------------------
    def retry(self, t):
        """No input, no match or a wrong PIN in an input step."""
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
        else:
            # verify, menu and anything_else all re-prompt; anything_else re-prompts
            # with retry_menu but still accepts yes / no / an option.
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
        self.retry(t)

    def verify_speech(self, t, text):
        self.digits = ""
        toks = _tokens(text)

        def is_digit_tok(tok):
            return tok in NUMBER_WORDS or tok.isdigit()

        digits = ""
        for i, tok in enumerate(toks):
            if tok in NUMBER_WORDS:
                digits += NUMBER_WORDS[tok]
            elif tok == "oh":
                # "oh" is a zero only inside a run of digits ("one oh two") or at
                # the end of one ("... three oh"); a leading "oh" is a filler.
                before = i > 0 and is_digit_tok(toks[i - 1])
                after = i + 1 < len(toks) and is_digit_tok(toks[i + 1])
                if before and (after or i + 1 == len(toks)):
                    digits += "0"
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
            self.set_timer("input", t + self.p["no_input"], "on_silence")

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
        # Clauses split at punctuation and at "but"/"just"/...; a negation
        # ("don't", "not") earlier in the same clause cancels a keyword.
        best = None
        for clause in re.split(r"[,.;:!?]", text.lower()):
            negated = False
            ctoks = _tokens(clause)
            for j, tok in enumerate(ctoks):
                if tok in CLAUSE_BREAKS:
                    negated = False
                elif tok in NEGATIONS:
                    negated = True
                elif not negated and best is None:
                    for opt, words in OPTION_WORDS:
                        if tok in words:
                            nxt = ctoks[j + 1] if j + 1 < len(ctoks) else ""
                            if tok == "open" and nxt in {"a", "an", "new", "my", "another", "up"}:
                                continue
                            best = opt
                            break
        if best:
            return best
        digits = [NUMBER_WORDS.get(tok, tok) for tok in toks]
        digits = [d for d in digits if d in DTMF_OPTIONS]
        if len(digits) == 1 and (len(toks) <= 2 or set(toks) & OPTION_CUES):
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
        no, yes = bool(toks & NO_WORDS), bool(toks & YES_WORDS)
        if no and not yes:
            self.goodbye(t, "completed")
        elif yes and not no:
            self.open_menu(t)
        else:                    # neither, or both ("no, I need more help"): re-prompt
            self.retry(t)

    def menu_dtmf(self, t, d):
        if d in DTMF_OPTIONS:
            self.choose(t, DTMF_OPTIONS[d])
        else:
            self.retry(t)

    # ---- transfer -------------------------------------------------------
    def start_transfer(self, t, queue):
        self.timers.clear()
        self.enter("transfer")
        end = self.say(t, "transfer_notice")
        self.transfer_queue = None
        self.set_timer("notice", end, "do_transfer", queue)

    def do_transfer(self, t, queue):
        self.prompt = None
        self.transfer_queue = queue
        if queue == FALLBACK_QUEUE:
            self.tried_fallback = True
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.set_timer("transfer", t + self.p["transfer_timeout"], "transfer_result", "no_answer")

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
            self.close(t, "transfer_failed", "transfer_failed")

    # ---- input dispatch -------------------------------------------------
    def on_user(self, t, text, conf):
        toks = _tokens(text)
        weak = not toks or all(tok in FILLERS for tok in toks)
        low = conf is not None and conf < self.p["min_conf"]
        if self.closing:
            return
        if self.step == "detect":
            if weak or low:          # noise, filler or low-confidence speech
                return
            self.amd = "human"
            self.start_human(t)
            return
        if self.step not in ("verify", "menu", "anything_else"):
            return
        if self.during_prompt(t):
            backchannel = all(tok in FILLERS or tok in BACKCHANNELS for tok in toks)
            if weak or low or backchannel:
                return
            self.interrupts.append({"t": _r(t), "prompt": self.prompt[0]})
        elif weak:
            return
        self.prompt = None
        self.timers.pop("input", None)
        if low:
            self.retry(t)
        elif self.step == "verify":
            self.verify_speech(t, text)
        elif self.step == "menu":
            self.menu_speech(t, text)
        else:
            self.anything_else_speech(t, text)

    def on_dtmf(self, t, d):
        if self.closing:
            return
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

    def on_hangup(self, t):
        self.finish(t, self.closing or "abandoned", "caller")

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

    if isinstance(lines, bytes):
        lines = lines.decode("utf-8", errors="replace")
    if isinstance(lines, str):          # a whole log passed as one string
        lines = lines.splitlines()

    for idx, raw in enumerate(lines or []):
        n = idx + 1
        if not isinstance(raw, str):
            try:
                raw = raw.decode("utf-8")
            except Exception:
                errors.append((n, "bad_json"))
                continue
        s = raw.strip().lstrip("\ufeff").strip()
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
            # Decide on a copy, so a rejected line leaves the call untouched.
            probe = copy.deepcopy(call)
            probe.fire_timers(t, inclusive=False, inclusive_names=("notice",))
            if probe.finished or probe.closing or probe.transfer_queue is None:
                errors.append((n, "stray_transfer"))
                continue
            call = probe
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
            call.on_hangup(t)

    if not call.finished:
        stop = end_t if ended else last_t
        if call.closing:
            call.outcome = call.closing
        else:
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
    ]
    actions = result.get("actions") or []
    # The t column is 6 wide (as in the brief) and widens for times >= 100 s.
    width = max([6] + [len("%.3f" % a.get("t", 0.0)) for a in actions])
    lines.append("%s  action    detail" % "t".rjust(width))
    for a in actions:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        lines.append(("%*.3f  %s  %s" % (width, a.get("t", 0.0), do.ljust(8), detail)).rstrip())
    if errors:
        lines.append("errors:")
        for n, code in errors:
            lines.append("  line %d: %s" % (n, code))
    return "\n".join(lines)
