"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a short text report.
"""

import json
import math
import re

EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DTMF_DIGITS = "0123456789*#"

FILLERS = {
    "uh", "um", "uhm", "umm", "uhh", "er", "erm", "ah", "eh", "hmm", "hm", "mm",
    "mhm", "mmhmm", "uh huh", "uh-huh", "ok", "okay", "k", "oh",
}

DIGIT_WORDS = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}

MENU_KEYWORDS = {
    "billing": ("billing", "bill", "bills", "payment", "payments", "pay", "invoice", "charge", "charges"),
    "cancel": ("cancel", "cancellation", "canceling", "cancelling", "cancelled", "canceled"),
    "hours": ("hours", "hour", "open", "opening", "close", "closing", "closed"),
    "agent": ("agent", "representative", "rep", "person", "human", "operator", "someone", "somebody"),
}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "please", "y"}
NO_WORDS = {"no", "nope", "nah", "nothing", "bye", "goodbye", "done", "n"}
# Polite "I'm done" phrasings; checked after YES_WORDS so "yes thanks" still means yes.
DONE_WORDS = {"thanks", "thank", "good", "fine", "set"}

# Timer kinds: an "action" fires at or before an event with the same time (the agent
# acts on schedule); a "wait" lets an event at exactly its deadline arrive in time.
ACTION, WAIT = "action", "wait"


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(float(x))
    except (OverflowError, ValueError):
        return False


def _r(t):
    return round(float(t), 6)


def _tokens(text):
    return re.findall(r"[a-z]+|\d+", text.lower())


def _is_filler(text):
    """True when the utterance is nothing but filler ("uh", "ok", ...): no digits, no words."""
    if re.search(r"\d", text):
        return False
    norm = " ".join(re.findall(r"[a-z]+", text.lower()))
    if not norm:
        return not re.search(r"\d", text)
    if norm in FILLERS:
        return True
    return all(w in FILLERS for w in norm.split())


def _digit_runs(text):
    """Runs of consecutive digit tokens, as (digits, first_token) pairs."""
    runs, cur, first = [], "", None
    for tok in _tokens(text):
        d = tok if tok.isdigit() else DIGIT_WORDS.get(tok)
        if d is None:
            if cur:
                runs.append((cur, first))
            cur, first = "", None
            continue
        if not cur:
            first = tok
        cur += d
    if cur:
        runs.append((cur, first))
    return runs


def _spoken_pin(text, n):
    """The n-digit PIN said in ``text``, or None when it holds no n-digit number.

    "oh it's 1234" gives 1234 (a lone "oh" is a filler, not a zero), "one moment
    please" gives None, and so does "1234 5".
    """
    found = []
    for digits, first in _digit_runs(text):
        if len(digits) > n and first == "oh":
            digits = digits[1:]          # "oh, one two three four"
        if len(digits) == n:
            found.append(digits)
        elif len(digits) > n:
            return None
    return found[0] if len(found) == 1 else None


def _menu_choice_speech(text):
    toks = _tokens(text)
    if "account" in toks and any(w in toks for w in ("close", "closing", "closed")):
        return "cancel"                  # "close my account"
    # A specific request (billing, cancel, hours) wins over a generic ask for a
    # person: "talk to someone about my bill" is billing.
    for tok in toks:
        for choice in ("billing", "cancel", "hours"):
            if tok in MENU_KEYWORDS[choice]:
                return choice
    if any(tok in MENU_KEYWORDS["agent"] for tok in toks):
        return "agent"
    if "front" in toks and "desk" in toks:
        return "agent"
    rest = [tok for tok in toks if tok not in FILLERS]   # "okay 2" -> ["2"]
    if len(rest) == 1:
        d = rest[0] if rest[0].isdigit() else DIGIT_WORDS.get(rest[0])
        if d in MENU_KEYS:
            return MENU_KEYS[d]
    return None


def _validate(ev):
    """Return an error code for a parsed event, or None if it is well formed."""
    if not isinstance(ev, dict):
        return "bad_json"
    if "t" not in ev or not _num(ev["t"]) or ev["t"] < 0:
        return "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in EVENT_TYPES:
        return "bad_type"
    if typ == "amd":
        if ev.get("result") not in AMD_RESULTS:
            return "bad_field"
    elif typ == "user":
        if not isinstance(ev.get("text"), str):
            return "bad_field"
        conf = ev.get("conf")
        if conf is not None and (not _num(conf) or conf < 0 or conf > 1):
            return "bad_field"
    elif typ == "dtmf":
        d = ev.get("digit")
        if not isinstance(d, str) or len(d) != 1 or d not in DTMF_DIGITS:
            return "bad_field"
    elif typ == "transfer":
        if ev.get("status") not in TRANSFER_STATUSES:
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
        self.errors = []

        self.connected = False
        self.ended_log = False
        self.last_t = None
        self.over = False          # the agent's part of the call is finished
        self.state = None          # detect, vm_wait, vm_play, verify, menu, anything_else,
                                   # notice, transfer_wait, closing, transferred
        self.timer = None          # (deadline, kind, name)
        self.prompt = None         # prompt currently playing
        self.prompt_end = None
        self.step_retries = 0
        self.wrong_pins = 0
        self.dtmf_buf = ""
        self.queue = None
        self.tried_fallback = False
        self.pending_outcome = None

    # ----- helpers -------------------------------------------------------------
    def step(self, name):
        if not self.steps or self.steps[-1] != name:
            self.steps.append(name)

    def say(self, t, prompt, listen=True):
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = t + self.p["prompt_len"]
        if listen:
            self.timer = (self.prompt_end + self.p["no_input"], WAIT, "no_input")
        self.dtmf_buf = ""

    def playing(self, t):
        return self.prompt is not None and t < self.prompt_end

    def finish(self, t, by, outcome=None):
        if outcome is not None:
            self.outcome = outcome
        self.over = True
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.timer = None
        self.prompt = None

    def agent_hangup(self, t):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(t, "agent", self.pending_outcome)

    def close(self, t, prompt, outcome):
        """Say a closing prompt, then hang up when it ends."""
        self.say(t, prompt, listen=False)
        self.state = "closing"
        self.pending_outcome = outcome
        self.timer = (t + self.p["prompt_len"], ACTION, "hangup")

    def start_transfer(self, t, queue):
        self.step("transfer")
        self.say(t, "transfer_notice", listen=False)
        self.state = "notice"
        self.queue = queue
        self.tried_fallback = queue == "front_desk"
        self.timer = (t + self.p["prompt_len"], ACTION, "do_transfer")

    def do_transfer(self, t, queue):
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.queue = queue
        self.state = "transfer_wait"
        self.prompt = None
        self.timer = (t + self.p["transfer_timeout"], WAIT, "transfer_timeout")

    def transfer_result(self, t, status):
        if status == "answered":
            self.state = "transferred"
            self.outcome = "transferred"
            self.transferred_to = self.queue
            self.timer = None
            return
        if not self.tried_fallback and self.queue != "front_desk":
            self.tried_fallback = True
            self.do_transfer(t, "front_desk")
            return
        self.close(t, "transfer_failed", "transfer_failed")

    def enter(self, t, state, prompt):
        self.state = state
        self.step(state)
        self.step_retries = 0
        self.say(t, prompt)

    def human(self, t, amd):
        self.amd = amd
        self.enter(t, "verify", "greet_verify")

    def machine(self, t):
        self.amd = "machine"
        self.step("vm")
        if not self.p["leave_voicemail"]:
            self.pending_outcome = "voicemail_skipped"
            self.agent_hangup(t)
            return
        self.state = "vm_wait"
        self.timer = (t + self.p["beep_timeout"], WAIT, "beep_timeout")

    def voicemail(self, t):
        self.say(t, "voicemail", listen=False)
        self.state = "vm_play"
        self.pending_outcome = "voicemail_left"
        self.timer = (t + self.p["vm_len"], ACTION, "hangup")

    def failure(self, t):
        """Silence or no match in a listening step: re-prompt or hand off."""
        if self.step_retries >= self.p["max_retries"]:
            self.start_transfer(t, "front_desk")
            return
        self.step_retries += 1
        self.retries += 1
        self.say(t, "retry_verify" if self.state == "verify" else "retry_menu")

    # ----- timers --------------------------------------------------------------
    def fire_timers(self, t, final=False):
        while self.timer is not None and not self.over:
            deadline, kind, name = self.timer
            due = deadline <= t if (kind == ACTION or final) else deadline < t
            if not due:
                return
            self.timer = None
            self.on_timer(deadline, name)

    def on_timer(self, t, name):
        if name == "amd_timeout":
            self.human(t, "unknown")
        elif name == "beep_timeout":
            self.voicemail(t)
        elif name == "hangup":
            self.agent_hangup(t)
        elif name == "do_transfer":
            self.do_transfer(t, self.queue)
        elif name == "transfer_timeout":
            self.transfer_result(t, "no_answer")
        elif name == "no_input":
            self.failure(t)

    # ----- events --------------------------------------------------------------
    def on_event(self, ln, ev):
        typ, t = ev["type"], float(ev["t"])
        if self.ended_log:
            self.errors.append((ln, "after_end"))
            return
        if self.last_t is not None and t < self.last_t:
            self.errors.append((ln, "out_of_order"))
            return
        if not self.connected and typ not in ("connect", "end"):
            self.errors.append((ln, "before_connect"))
            return
        if typ == "connect" and self.connected:
            self.errors.append((ln, "dup_connect"))
            return

        self.fire_timers(t)
        self.last_t = t                  # time has moved on, even for a stray event
        if typ == "transfer" and self.state != "transfer_wait":
            self.errors.append((ln, "stray_transfer"))
            return

        if typ == "end":
            self.ended_log = True
            self.fire_timers(t, final=True)
            if self.ended_at is None and not self.over:
                self.ended_at = _r(t)
            return
        if typ == "connect":
            self.connected = True
            self.state = "detect"
            self.step("detect")
            self.timer = (t + self.p["amd_timeout"], WAIT, "amd_timeout")
            return
        if self.over:
            return
        if typ == "hangup":
            if self.state == "transferred":
                self.finish(t, "caller")
            elif self.state == "vm_play":
                # The machine cut the recording short; the message was still left.
                self.finish(t, "caller", "voicemail_left")
            elif self.state == "closing" and self.pending_outcome in (
                    "completed", "verify_failed", "transfer_failed"):
                self.finish(t, "caller", self.pending_outcome)
            else:
                self.finish(t, "caller", "abandoned")
            return
        handler = getattr(self, "ev_" + self.state, None) if self.state else None
        if handler is not None:
            handler(t, ev)

    def ev_detect(self, t, ev):
        typ = ev["type"]
        if typ == "amd":
            if ev["result"] == "machine":
                self.timer = None
                self.machine(t)
            else:
                self.timer = None
                self.human(t, ev["result"])
        elif typ in ("user", "dtmf"):
            self.timer = None
            self.human(t, "human")

    def ev_transfer_wait(self, t, ev):
        if ev["type"] == "transfer":
            self.timer = None
            self.transfer_result(t, ev["status"])

    def ev_vm_wait(self, t, ev):
        if ev["type"] == "beep":
            self.timer = None
            self.voicemail(t)

    def _input(self, t, ev):
        """Return ("speech", text) / ("dtmf", digit) for usable input, else None.

        Records a barge-in when the input lands while a prompt is playing.
        """
        if ev["type"] == "user":
            text = ev["text"]
            conf = ev.get("conf")
            conf = 1.0 if conf is None else conf
            if not text.strip() or _is_filler(text):
                return None
            if conf < self.p["min_conf"]:
                # Never a barge-in; once the prompt is over it is a no-match.
                return None if self.playing(t) else ("nomatch", None)
            kind, val = "speech", text
        elif ev["type"] == "dtmf":
            kind, val = "dtmf", ev["digit"]
        else:
            return None
        if self.playing(t):
            self.interrupts.append({"t": _r(t), "prompt": self.prompt})
            self.prompt_end = t
        return kind, val

    def ev_verify(self, t, ev):
        inp = self._input(t, ev)
        if inp is None:
            return
        kind, val = inp
        n = len(str(self.p["pin"]))
        if kind == "nomatch":
            self.failure(t)
            return
        if kind == "dtmf":
            if val == "*":
                self.dtmf_buf = ""
                self.timer = (t + self.p["no_input"], WAIT, "no_input")
                return
            if val == "#":
                if not self.dtmf_buf:
                    self.failure(t)
                    return
                entered = self.dtmf_buf
            else:
                self.dtmf_buf += val
                if len(self.dtmf_buf) < n:
                    self.timer = (t + self.p["no_input"], WAIT, "no_input")
                    return
                entered = self.dtmf_buf
            self.dtmf_buf = ""
        else:
            entered = _spoken_pin(val, n)
            if entered is None and self.dtmf_buf:
                # Keys first, then the rest spoken: "1", "2", "three four".
                runs = _digit_runs(val)
                if len(runs) == 1 and len(self.dtmf_buf) + len(runs[0][0]) == n:
                    entered = self.dtmf_buf + runs[0][0]
            if entered is None:
                self.failure(t)
                return
            self.dtmf_buf = ""
        self.check_pin(t, entered)

    def check_pin(self, t, entered):
        if entered == str(self.p["pin"]):
            self.verified = True
            self.enter(t, "menu", "menu")
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.close(t, "goodbye", "verify_failed")
            return
        self.retries += 1                # a re-prompt, like any other retry_verify
        self.say(t, "retry_verify")

    def choose(self, t, choice):
        if choice == "hours":
            self.enter(t, "anything_else", "hours")
        else:
            self.start_transfer(t, QUEUES[choice])

    def ev_menu(self, t, ev):
        inp = self._input(t, ev)
        if inp is None:
            return
        kind, val = inp
        if kind == "nomatch":
            choice = None
        else:
            choice = MENU_KEYS.get(val) if kind == "dtmf" else _menu_choice_speech(val)
        if choice is None:
            self.failure(t)
        else:
            self.choose(t, choice)

    def ev_anything_else(self, t, ev):
        inp = self._input(t, ev)
        if inp is None:
            return
        kind, val = inp
        if kind == "nomatch":
            self.failure(t)
            return
        if kind == "dtmf":
            choice = MENU_KEYS.get(val)
            if choice is None:
                self.failure(t)
            else:
                self.choose(t, choice)
            return
        choice = _menu_choice_speech(val)
        if choice is not None:
            self.choose(t, choice)
            return
        toks = set(_tokens(val))
        if (toks & NO_WORDS or ("that" in toks and "all" in toks)
                or ("not" in toks and "really" in toks)):
            self.close(t, "goodbye", "completed")
        elif toks & YES_WORDS:
            self.enter(t, "menu", "menu")
        elif toks & DONE_WORDS:
            self.close(t, "goodbye", "completed")
        else:
            self.failure(t)

    # ----- result --------------------------------------------------------------
    def result(self):
        outcome = self.outcome
        if not self.connected:
            outcome = "no_answer"
        elif outcome is None:
            outcome = "incomplete"
        return {
            "outcome": outcome,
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
    params = {
        "amd_timeout": amd_timeout, "beep_timeout": beep_timeout, "no_input": no_input,
        "max_retries": max_retries, "min_conf": min_conf, "prompt_len": prompt_len,
        "vm_len": vm_len, "transfer_timeout": transfer_timeout, "pin": pin,
        "leave_voicemail": leave_voicemail,
    }
    call = _Call(params)
    for ln, raw in enumerate(lines or [], start=1):
        if isinstance(raw, bytes):
            try:
                raw = raw.decode("utf-8")
            except UnicodeDecodeError:
                call.errors.append((ln, "bad_json"))
                continue
        if not isinstance(raw, str):
            call.errors.append((ln, "bad_json"))
            continue
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        try:
            ev = json.loads(s)
        except (ValueError, RecursionError):
            call.errors.append((ln, "bad_json"))
            continue
        code = _validate(ev)
        if code:
            call.errors.append((ln, code))
            continue
        call.on_event(ln, ev)
    return call.result()


def _fmt_t(t):
    return "-" if t is None else "%.3f" % t


def summary(result: dict) -> str:
    outcome = result.get("outcome")
    to = result.get("transferred_to")
    head = "outcome: %s" % outcome
    if to:
        head += " -> %s" % to
    amd = result.get("amd") or "-"
    verified = "yes" if result.get("verified") else "no"
    errors = result.get("errors") or []
    out = [
        "CALL SUMMARY",
        head,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            amd, verified, result.get("retries") or 0, len(result.get("interrupts") or []),
            len(errors)),
        "ended: %s  by: %s" % (_fmt_t(result.get("ended_at")), result.get("hung_up_by") or "-"),
    ]
    actions = result.get("actions") or []
    # The time column is 6 wide in the brief's layout; widen it (header too) for t >= 100.
    width = max([6] + [len("%.3f" % a.get("t", 0.0)) for a in actions])
    out.append("%*s  action    detail" % (width, "t"))
    for a in actions:
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        out.append(("%*.3f  %-8s  %s" % (width, a.get("t", 0.0), do, detail)).rstrip())
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
