"""Replay one outbound voice-agent call from its JSON Lines event log.

``run_call(lines, ...)`` simulates the agent's call logic over the events and
returns what the agent did and how the call ended; ``summary(result)`` renders
that result as a short text report.  Standard library only, never raises on a
messy log: bad lines are recorded in ``errors`` as ``(line_number, code)``.

Decisions the brief leaves open (kept deliberately simple):

* Time is driven by the log.  A timer (AMD, beep, no-input, end of a prompt,
  transfer) fires before an event only if its deadline is strictly earlier
  than the event's ``t``; an event exactly at a deadline wins ("up to").  At
  ``end`` (or the last line, if there is no ``end``) timers due at or before
  that time fire, then an unfinished call is ``incomplete``.
* AMD ``unknown`` or an AMD timeout is handled like a human (``amd`` is then
  ``"unknown"``).  Any caller speech or key press while waiting for AMD means
  human.  A machine whose beep never comes gets the voicemail at the beep
  timeout; a beep heard before the AMD result starts the voicemail as soon
  as AMD says machine.
* Filler ("uh", "ok", "oh", ...) and speech below ``min_conf`` are ignored
  everywhere, AMD wait included: they neither interrupt a prompt, nor count
  as an answer, nor mark the call as human.
* A spoken PIN is an attempt only if it gives at least ``len(pin)`` digits
  or is mostly digits; other speech is a no-match.  "oh", "for", "to" are
  digits only next to a real digit.  Keyed digits followed by spoken ones
  are joined.
* Menu speech: a topic (billing, cancel, hours) beats a request for a
  person, the first topic said wins, negated words are skipped, and
  "close my account" is cancel while "open" / "close" alone is hours.
* Only the question prompts (greet_verify, retry_verify, menu, retry_menu,
  hours) can be talked over; input during other prompts is ignored.  A prompt
  is interrupted at most once.
* Three wrong PINs end the call with ``goodbye``.  Every re-prompt in a step
  (wrong PIN, silence, no-match) counts toward ``max_retries``; once it is
  reached the next one hands off to ``front_desk``, unless it is the third
  wrong PIN.  ``retries`` in the result counts every re-prompt said.  A keyed PIN is
  checked once ``len(pin)`` digits are in (``#`` submits early, ``*``
  clears); a partial keyed PIN followed by silence counts as a wrong PIN.
* ``hours`` asks "anything else?": a menu choice routes, "no" / "thanks"
  says goodbye (``completed``), "yes" says the menu again; silence or
  anything else gets ``retry_menu`` like any other no-input / no-match
  (counted from zero after ``hours``), then ``front_desk``.
* A failed transfer to any queue but ``front_desk`` is retried once at
  ``front_desk`` straight away (a failed ``front_desk`` transfer is that one
  try already); if that fails too the agent says
  ``transfer_failed`` and hangs up.  No status within ``transfer_timeout``
  counts as ``no_answer``.
* Bad ``run_call`` parameters fall back to their defaults.  The summary's
  time column is 6 wide, wider only when a time needs it (>= 100 s).
* A caller hang-up during ``goodbye`` / ``transfer_failed`` keeps the outcome
  already decided (``hung_up_by`` = caller); any other hang-up before the end
  is ``abandoned``.
"""

import json
import math
import re

__all__ = ["run_call", "summary"]

TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
DIGITS = "0123456789*#"

FILLER = {"uh", "um", "umm", "uhm", "er", "erm", "ah", "oh", "hm", "hmm",
          "mm", "mhm", "ok", "okay", "uh-huh", "uhhuh", "huh"}
# Number words that are always digits ...
NUM_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
             "five": "5", "six": "6", "seven": "7", "eight": "8",
             "nine": "9"}
# ... and words that are digits only next to a real digit ("one two three
# for", "oh one two three"), never on their own ("oh it's ...", "talk to").
WEAK_NUM_WORDS = {"oh": "0", "o": "0", "won": "1", "to": "2", "too": "2",
                  "for": "4", "fore": "4", "ate": "8"}
MENU_WORDS = {
    "billing": ("billing", "bill", "bills", "payment", "payments", "invoice",
                "invoices", "charge", "charges", "balance"),
    "cancel": ("cancel", "cancellation", "cancelling", "canceling",
               "cancelled", "canceled", "unsubscribe", "terminate"),
    "hours": ("hours", "hour"),
    "agent": ("agent", "representative", "operator", "person", "human",
              "someone", "somebody"),
}
# "open" / "close" mean hours ("when do you close?") unless they take an
# object ("open a ticket"); "close my account" means cancel.
HOURS_VERBS = ("open", "opening", "opened", "close", "closing", "closed")
CLOSE_VERBS = ("close", "closing", "shut")
ACCOUNT_WORDS = ("account", "accounts", "subscription", "service", "plan",
                 "membership", "line")
OBJECT_WORDS = ("a", "an", "my", "the", "our", "this", "that", "account",
                "ticket", "case", "claim", "new")
NEGATIONS = {"not", "don't", "dont", "never", "doesn't", "doesnt", "didn't",
             "didnt", "won't", "wont", "without", "nor"}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}
YES_WORDS = {"yes", "yeah", "yep", "sure", "please", "yup"}
NO_WORDS = {"no", "nope", "nothing", "bye", "goodbye"}
NO_PHRASES = ("that's all", "that is all", "all set", "i'm done", "im done")
THANKS_WORDS = {"thanks", "thank", "thx", "cheers"}

INTERRUPTIBLE = {"greet_verify", "retry_verify", "menu", "retry_menu",
                 "hours"}


def _r(x):
    return round(float(x), 6)


def _words(text):
    return re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", text.lower())


def _is_filler(text):
    words = _words(text)
    if not words:
        return True
    return all(w in FILLER or w.replace("-", "") in FILLER for w in words)


def _spoken_digits(text, pin_len=4):
    """Return the PIN digits spoken in ``text``, or "" if it is no attempt.

    Digits come from runs of adjacent digit tokens (``1234``, ``1 2 3 4``,
    ``one two three four``).  Weak words ("oh", "for", "to", ...) count only
    inside a run that has a real digit, and are trimmed from the run's edges
    while the run is longer than the PIN.  The utterance is a PIN attempt
    only if it gives at least ``pin_len`` digits or is mostly digits, so
    "I have two kids" or "hold on one second" is a no-match, not a wrong PIN.
    """
    toks = re.findall(r"[a-z]+(?:'[a-z]+)*|\d+", text.lower())
    runs, cur = [], []
    for w in toks:
        if w.isdigit():
            cur.append((w, True))
        elif w in NUM_WORDS:
            cur.append((NUM_WORDS[w], True))
        elif w in WEAK_NUM_WORDS:
            cur.append((WEAK_NUM_WORDS[w], False))
        else:
            if cur:
                runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    digits, n_tok = "", 0
    for run in runs:
        if not any(strong for _, strong in run):
            continue
        while (len("".join(d for d, _ in run)) > pin_len and not run[0][1]):
            run = run[1:]
        while (len("".join(d for d, _ in run)) > pin_len and not run[-1][1]):
            run = run[:-1]
        digits += "".join(d for d, _ in run)
        n_tok += len(run)
    if not digits:
        return ""
    if len(digits) >= pin_len or 2 * n_tok >= len(toks):
        return digits
    return ""


def _menu_choice(text):
    """Map an utterance to billing / cancel / hours / agent, or None.

    A topic (billing, cancel, hours) beats a plain request for a person
    ("can someone help with my bill" is billing); among topics the first one
    said wins.  A word with a negation in the four words before it is
    ignored ("I don't want to cancel, just billing" is billing).
    """
    words = _words(text)
    topics, agent = [], False
    for i, w in enumerate(words):
        if any(p in NEGATIONS for p in words[max(0, i - 4):i]):
            continue
        nxt = words[i + 1:i + 4]
        item = None
        if w in CLOSE_VERBS and any(x in ACCOUNT_WORDS for x in nxt):
            item = "cancel"
        elif w in HOURS_VERBS:
            if not (nxt and nxt[0] in OBJECT_WORDS):
                item = "hours"
        else:
            for name, keys in MENU_WORDS.items():
                if w in keys:
                    item = name
                    break
        if item == "agent":
            agent = True
        elif item:
            topics.append(item)
    if topics:
        return topics[0]
    return "agent" if agent else None


def _number(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(float(v))
    except (OverflowError, ValueError):
        return False


def _param(v, default, conv=float):
    """Coerce a run_call parameter; fall back to the default if unusable."""
    try:
        x = conv(v)
    except Exception:
        return conv(default)
    if isinstance(x, float) and not math.isfinite(x):
        return conv(default)
    return x


def _parse(raw):
    """Return (event, None) or (None, error_code) or (None, None) to skip."""
    if not isinstance(raw, str):
        if isinstance(raw, (bytes, bytearray)):
            try:
                raw = raw.decode("utf-8")
            except Exception:
                return None, "bad_json"
        else:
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
    if not _number(t) or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in TYPES:
        return None, "bad_type"
    out = {"t": float(t), "type": typ}
    if typ == "amd":
        res = ev.get("result")
        if not isinstance(res, str) or res.strip().lower() not in AMD_RESULTS:
            return None, "bad_field"
        out["result"] = res.strip().lower()
    elif typ == "user":
        text = ev.get("text")
        if not isinstance(text, str):
            return None, "bad_field"
        conf = ev.get("conf")
        if conf is None:
            conf = 1.0
        elif not _number(conf) or conf < 0 or conf > 1:
            return None, "bad_field"
        out["text"] = text
        out["conf"] = float(conf)
    elif typ == "dtmf":
        d = ev.get("digit")
        if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 9:
            d = str(d)
        if not isinstance(d, str) or len(d.strip()) != 1 \
                or d.strip() not in DIGITS:
            return None, "bad_field"
        out["digit"] = d.strip()
    elif typ == "transfer":
        st = ev.get("status")
        if not isinstance(st, str) or st.strip().lower() not in TRANSFER_STATUSES:
            return None, "bad_field"
        out["status"] = st.strip().lower()
    return out, None


class _Call:
    def __init__(self, amd_timeout, beep_timeout, no_input, max_retries,
                 min_conf, prompt_len, vm_len, transfer_timeout, pin,
                 leave_voicemail):
        self.amd_timeout = _param(amd_timeout, 3.0)
        self.beep_timeout = _param(beep_timeout, 5.0)
        self.no_input = _param(no_input, 5.0)
        self.max_retries = _param(max_retries, 2, int)
        self.min_conf = _param(min_conf, 0.6)
        self.prompt_len = _param(prompt_len, 2.0)
        self.vm_len = _param(vm_len, 12.0)
        self.transfer_timeout = _param(transfer_timeout, 20.0)
        self.pin = "1234" if pin is None else _param(pin, "1234", str)
        self.leave_voicemail = bool(leave_voicemail)

        self.phase = "pre"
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
        self.errors = []

        self.timers = {}          # name -> (deadline, callback)
        self.prompt = None        # current prompt id
        self.prompt_end = None    # time the prompt stops playing
        self.step_retries = 0
        self.wrong_pins = 0
        self.keyed = ""
        self.queue = None
        self.pending_outcome = None
        self.beep_seen = False

    # ---- bookkeeping -------------------------------------------------
    def step(self, name):
        if not self.steps or self.steps[-1] != name:
            self.steps.append(name)

    def set_timer(self, name, deadline, cb):
        self.timers[name] = (_r(deadline), cb)

    def clear_timers(self):
        self.timers.clear()

    def run_timers(self, t, inclusive):
        while self.timers and not self.done:
            name, (dl, cb) = min(self.timers.items(), key=lambda kv: kv[1][0])
            if dl < t or (inclusive and dl <= t):
                del self.timers[name]
                cb(dl)
            else:
                break

    def finish(self, t, outcome, by):
        self.done = True
        self.phase = "done"
        self.outcome = outcome
        self.ended_at = _r(t) if t is not None else None
        self.hung_up_by = by
        self.clear_timers()
        self.prompt = None

    # ---- agent actions ----------------------------------------------
    def say(self, t, prompt, length=None):
        length = self.prompt_len if length is None else float(length)
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = prompt
        self.prompt_end = _r(t + length)
        self.timers.pop("noinput", None)
        if prompt in INTERRUPTIBLE:
            self.set_timer("noinput", t + length + self.no_input,
                           self.on_noinput)
        return self.prompt_end

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(t, outcome, "agent")

    def ask(self, t, prompt):
        self.keyed = ""
        self.say(t, prompt)

    def close(self, t, outcome, prompt="goodbye"):
        self.clear_timers()
        self.phase = "closing"
        self.pending_outcome = outcome
        end = self.say(t, prompt)
        self.set_timer("closing", end,
                       lambda tt: self.agent_hangup(tt, outcome))

    def handoff(self, t, queue):
        self.clear_timers()
        self.step("transfer")
        self.phase = "notice"
        end = self.say(t, "transfer_notice")
        self.set_timer("notice", end, lambda tt: self.do_transfer(tt, queue))

    def do_transfer(self, t, queue):
        self.clear_timers()
        self.phase = "transfer"
        self.queue = queue
        self.prompt = None
        self.actions.append({"t": _r(t), "do": "transfer", "to": queue})
        self.set_timer("transfer", t + self.transfer_timeout,
                       lambda tt: self.transfer_result(tt, "no_answer"))

    def transfer_result(self, t, status):
        self.timers.pop("transfer", None)
        if status == "answered":
            self.transferred_to = self.queue
            self.finish(t, "transferred", None)
        elif self.queue != "front_desk":
            self.do_transfer(t, "front_desk")
        else:
            self.close(t, "transfer_failed", "transfer_failed")

    # ---- detection / voicemail --------------------------------------
    def on_connect(self, t):
        self.connected = True
        self.phase = "detect"
        self.step("detect")
        self.set_timer("amd", t + self.amd_timeout,
                       lambda tt: self.start_human(tt, "unknown"))

    def start_human(self, t, amd):
        self.timers.pop("amd", None)
        self.amd = amd
        self.phase = "verify"
        self.step("verify")
        self.step_retries = 0
        self.ask(t, "greet_verify")

    def start_machine(self, t):
        self.timers.pop("amd", None)
        self.amd = "machine"
        if not self.leave_voicemail:
            self.agent_hangup(t, "voicemail_skipped")
            return
        self.step("vm")
        if self.beep_seen:      # the beep came before the AMD result
            self.leave_vm(t)
            return
        self.phase = "beep_wait"
        self.set_timer("beep", t + self.beep_timeout, self.leave_vm)

    def leave_vm(self, t):
        self.timers.pop("beep", None)
        self.phase = "vm"
        end = self.say(t, "voicemail", self.vm_len)
        self.set_timer("vm", end,
                       lambda tt: self.agent_hangup(tt, "voicemail_left"))

    # ---- dialogue -----------------------------------------------------
    def barge(self, t):
        """Record an interrupt if t falls inside a talk-over-able prompt."""
        if (self.prompt in INTERRUPTIBLE and self.prompt_end is not None
                and t < self.prompt_end):
            self.interrupts.append({"t": _r(t), "prompt": self.prompt})
            self.prompt_end = _r(t)

    def no_match(self, t):
        if self.step_retries < self.max_retries:
            self.step_retries += 1
            self.retries += 1
            self.ask(t, "retry_verify" if self.phase == "verify"
                     else "retry_menu")
        else:
            self.handoff(t, "front_desk")

    def on_noinput(self, t):
        if self.phase == "verify":
            if self.keyed:
                self.check_pin(t, self.keyed)
            else:
                self.no_match(t)
        elif self.phase == "menu":
            self.no_match(t)
        elif self.phase == "anything_else":
            self.anything_else_retry(t)

    def anything_else_retry(self, t):
        """Silence or no match after "hours": re-prompt with the menu."""
        self.phase = "menu"
        self.step("menu")
        self.no_match(t)

    def check_pin(self, t, digits):
        self.keyed = ""
        if digits == self.pin:
            self.verified = True
            self.enter_menu(t)
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.close(t, "verify_failed")
        else:
            self.no_match(t)

    def enter_menu(self, t, prompt="menu"):
        self.phase = "menu"
        self.step("menu")
        self.step_retries = 0
        self.ask(t, prompt)

    def route(self, t, item):
        if item == "hours":
            self.phase = "anything_else"
            self.step("anything_else")
            self.step_retries = 0
            self.ask(t, "hours")
        else:
            self.handoff(t, QUEUES[item])

    def on_speech(self, t, text):
        if self.phase == "verify":
            digits = _spoken_digits(text, len(self.pin))
            if not digits:
                self.no_match(t)
            else:
                if (self.keyed
                        and len(self.keyed) + len(digits) <= len(self.pin)):
                    digits = self.keyed + digits   # keyed, then spoken
                self.check_pin(t, digits)
        elif self.phase == "menu":
            item = _menu_choice(text)
            if item:
                self.route(t, item)
            else:
                self.no_match(t)
        elif self.phase == "anything_else":
            item = _menu_choice(text)
            words = set(_words(text))
            if item:
                self.route(t, item)
            elif words & NO_WORDS or any(p in text.lower()
                                         for p in NO_PHRASES):
                self.close(t, "completed")
            elif words & YES_WORDS:
                self.enter_menu(t)
            elif words & THANKS_WORDS:
                self.close(t, "completed")
            else:
                self.anything_else_retry(t)

    def on_key(self, t, d):
        if self.phase == "verify":
            if d == "*":
                self.keyed = ""
            elif d == "#":
                if self.keyed:
                    self.check_pin(t, self.keyed)
                    return
                self.no_match(t)
                return
            else:
                self.keyed += d
                if len(self.keyed) >= len(self.pin):
                    self.check_pin(t, self.keyed)
                    return
            self.set_timer("noinput", t + self.no_input, self.on_noinput)
        elif self.phase in ("menu", "anything_else"):
            item = MENU_KEYS.get(d)
            if item:
                self.route(t, item)
            elif self.phase == "menu":
                self.no_match(t)
            else:
                self.anything_else_retry(t)

    # ---- event dispatch ----------------------------------------------
    def handle(self, ev):
        t, typ = ev["t"], ev["type"]
        if self.done:
            return
        if typ == "connect":
            self.on_connect(t)
        elif typ == "hangup":
            if self.phase == "closing":
                self.finish(t, self.pending_outcome, "caller")
            else:
                self.finish(t, "abandoned", "caller")
        elif typ == "amd":
            if self.phase == "detect":
                if ev["result"] == "machine":
                    self.start_machine(t)
                else:
                    self.start_human(t, ev["result"])
        elif typ == "beep":
            if self.phase == "beep_wait":
                self.leave_vm(t)
            elif self.phase == "detect":
                self.beep_seen = True
        elif typ == "transfer":
            self.transfer_result(t, ev["status"])
        elif typ in ("user", "dtmf"):
            if typ == "user" and (ev["conf"] < self.min_conf
                                  or _is_filler(ev["text"])):
                return          # filler / low confidence: ignored everywhere
            if self.phase == "detect":
                self.start_human(t, "human")
                return
            if self.phase not in ("verify", "menu", "anything_else"):
                return
            if typ == "user":
                self.barge(t)
                self.on_speech(t, ev["text"])
            else:
                self.barge(t)
                self.on_key(t, ev["digit"])

    def result(self):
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


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0,
             max_retries=2, min_conf=0.6, prompt_len=2.0, vm_len=12.0,
             transfer_timeout=20.0, pin="1234", leave_voicemail=True) -> dict:
    """Replay one call's event log and return what the agent did."""
    call = _Call(amd_timeout, beep_timeout, no_input, max_retries, min_conf,
                 prompt_len, vm_len, transfer_timeout, pin, leave_voicemail)
    if lines is None:
        lines = []
    elif isinstance(lines, (str, bytes, bytearray)):
        if isinstance(lines, (bytes, bytearray)):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except Exception:
        lines = []

    last_t = None
    end_t = None
    for n, raw in enumerate(lines, start=1):
        try:
            ev, err = _parse(raw)
        except Exception:
            ev, err = None, "bad_json"
        if err:
            call.errors.append((n, err))
            continue
        if ev is None:
            continue
        t, typ = ev["t"], ev["type"]
        if end_t is not None:
            call.errors.append((n, "after_end"))
            continue
        if last_t is not None and t < last_t:
            call.errors.append((n, "out_of_order"))
            continue
        last_t = t
        call.run_timers(t, inclusive=(typ == "end"))
        if typ == "end":
            end_t = t
            continue
        if typ == "connect":
            if call.connected:
                call.errors.append((n, "dup_connect"))
                continue
        elif not call.connected:
            call.errors.append((n, "before_connect"))
            continue
        if typ == "transfer" and call.phase != "transfer":
            call.errors.append((n, "stray_transfer"))
            continue
        call.handle(ev)

    stop = end_t if end_t is not None else last_t
    if not call.done:
        if stop is not None:
            call.run_timers(stop, inclusive=True)
        if not call.done:
            call.finish(stop, "incomplete" if call.connected else "no_answer",
                        None)
    return call.result()


def _fmt_t(t):
    try:
        return "%.3f" % float(t)
    except (TypeError, ValueError):
        return "-"


def summary(result: dict) -> str:
    """Render a run_call result as the CALL SUMMARY text."""
    r = result if isinstance(result, dict) else {}
    outcome = r.get("outcome") or "-"
    to = r.get("transferred_to")
    lines = ["CALL SUMMARY",
             "outcome: %s%s" % (outcome, " -> %s" % to if to else "")]
    errors = r.get("errors") or []
    interrupts = r.get("interrupts") or []
    lines.append("amd: %s  verified: %s  retries: %s  interrupts: %d  "
                 "errors: %d" % (r.get("amd") or "-",
                                 "yes" if r.get("verified") else "no",
                                 r.get("retries", 0) or 0,
                                 len(interrupts), len(errors)))
    lines.append("ended: %s  by: %s" % (_fmt_t(r.get("ended_at")),
                                        r.get("hung_up_by") or "-"))
    rows = []
    for a in r.get("actions") or []:
        if not isinstance(a, dict):
            continue
        do = a.get("do", "")
        if do == "say":
            detail = a.get("prompt", "")
        elif do == "transfer":
            detail = a.get("to", "")
        else:
            detail = ""
        rows.append((_fmt_t(a.get("t")), do, detail))
    # The time column is 6 wide as in the brief, wider only for t >= 100.
    w = max([6] + [len(t) for t, _, _ in rows])
    lines.append("%*s  %-8s  %s" % (w, "t", "action", "detail"))
    for t, do, detail in rows:
        lines.append(("%*s  %-8s  %s" % (w, t, do, detail)).rstrip())
    if errors:
        lines.append("errors:")
        for e in errors:
            try:
                ln, code = e
            except (TypeError, ValueError):
                continue
            lines.append("  line %s: %s" % (ln, code))
    return "\n".join(lines)
