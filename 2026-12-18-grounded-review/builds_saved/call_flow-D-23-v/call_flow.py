"""Replay one outbound voice-agent call from a JSON Lines event log.

``run_call(lines, ...)`` returns what the agent did and how the call ended;
``summary(result)`` renders that result as a short text report.

Decisions where the brief leaves room (all deliberate, all tested):

* Time: events are applied in log order. Before an event at time ``t`` the
  agent's own scheduled steps (end of a prompt -> transfer / hangup, end of a
  voicemail) fire when due at or before ``t``; timeouts (AMD, beep, no-input,
  transfer) fire only when strictly before ``t``, so an event arriving exactly
  at a timeout wins. An ``end`` event at ``T`` fires everything due by ``T``.
* AMD: a ``user`` event (any speech, fillers and low-confidence included) or
  a ``dtmf`` event before the detector answers means human (``amd`` = "human"). ``unknown`` and an AMD timeout (``amd`` = "unknown")
  are treated as human.
* Machine: voicemail starts at the beep, or at the beep timeout if no beep
  comes; the agent hangs up ``vm_len`` later. With ``leave_voicemail`` off the
  agent hangs up as soon as the machine is detected.
* Barge-in: user speech (non-filler, ``conf`` >= ``min_conf``) or a key press
  during ``greet_verify``, ``retry_verify``, ``menu``, ``retry_menu`` or
  ``hours`` cuts the prompt (an interrupt) and is handled at once. Fillers and
  low-confidence speech during a prompt are ignored. Other prompts cannot be
  interrupted; input during them is ignored.
* After a prompt: fillers are ignored; low-confidence speech counts as no
  match. Silence is ``no_input`` seconds after the prompt ends (or after the
  last key press of a partial PIN).
* PIN: spoken digits ("1 2 3 4", "one two three four", "1234") or keys; '*'
  clears keys, '#' submits them. Any attempt that is not the PIN counts as a
  wrong PIN (re-prompted with ``retry_verify``); the third wrong PIN says
  ``goodbye`` and hangs up (``verify_failed``). Speech with no digits is no
  match.
* Retries: silence / no match re-prompts up to ``max_retries`` times per step;
  the next failure hands off to ``front_desk``. ``retries`` counts every
  re-prompt said (``retry_verify`` and ``retry_menu``, wrong PINs included).
* Hours: say ``hours`` (it ends by asking "anything else?"), step
  ``anything_else``: a menu choice is handled, yes -> ``menu``, no / thanks
  -> ``goodbye`` and hang up (``completed``); silence or anything else ->
  ``retry_menu`` (the general silence / no-match rule, then ``front_desk``).
* Transfer: ``transfer_notice`` is said, the transfer starts when it ends. A
  status other than answered (or no status within ``transfer_timeout``) moves
  the call to ``front_desk`` at once, unless the failed target was already
  ``front_desk``; then ``transfer_failed`` is said and the agent hangs up.
* Outcomes: no connect -> ``no_answer``; caller/machine hangs up in the
  machine flow -> ``no_answer``; caller hangs up during detection or the human
  flow -> ``abandoned``; caller hangs up during a closing prompt keeps the
  planned outcome; log ends with the call still running -> ``incomplete``.
* ``ended_at``: time of the agent's hangup, the caller's hangup, the answered
  transfer, or the ``end`` event (else the last valid event time).
"""

import copy
import json
import math
import re

AMD_RESULTS = ("human", "machine", "unknown")
TRANSFER_STATUSES = ("answered", "busy", "no_answer", "failed")
EVENT_TYPES = ("connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end")
DTMF_KEYS = set("0123456789*#")

INTERRUPTIBLE = {"greet_verify", "retry_verify", "menu", "retry_menu", "hours"}

FILLERS = {"uh", "um", "uhm", "umm", "er", "erm", "ah", "eh", "hm", "hmm", "mm",
           "mhm", "ok", "okay", "uhhuh", "uh-huh"}
NUM_WORDS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3",
             "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
             "nine": "9"}
MENU_WORDS = {
    "billing": ("bill", "billing", "bills", "payment", "payments", "invoice", "charge", "charges"),
    "cancel": ("cancel", "cancellation", "cancelling", "canceling", "unsubscribe"),
    "hours": ("hours", "open", "opening", "close", "closing"),
    "agent": ("agent", "representative", "operator", "human", "person", "someone"),
}
MENU_KEYS = {"1": "billing", "2": "cancel", "3": "hours", "0": "agent"}
YES_WORDS = {"yes", "yeah", "yep", "yup", "sure"}
NO_WORDS = {"no", "nope", "nah", "bye", "goodbye", "thanks", "thank", "done",
            "nothing", "all"}
QUEUES = {"billing": "billing", "cancel": "retention", "agent": "front_desk"}

# timer classes: agent-scheduled steps fire at t <= now, timeouts at t < now
AGENT_TIMERS = {"vm_done", "do_transfer", "hangup"}


def _tokens(text):
    return re.findall(r"[a-z0-9']+(?:-[a-z0-9']+)*", text.lower())


def _is_filler(text):
    toks = _tokens(text)
    if not toks:
        return False
    return all(tok.replace("'", "") in FILLERS for tok in toks)


def _digits(text):
    out = []
    for tok in _tokens(text):
        for part in tok.split("-"):
            if part in NUM_WORDS:
                out.append(NUM_WORDS[part])
            else:
                out.extend(ch for ch in part if ch.isdigit())
    return "".join(out)


def _menu_choice(text):
    toks = set(tok.replace("'", "") for tok in _tokens(text))
    found = [name for name, words in MENU_WORDS.items() if toks & set(words)]
    return found[0] if len(found) == 1 else None


def _num(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(float(x))
    except OverflowError:  # an int too large for a float is not a usable number
        return False


def _r(x):
    return round(x, 6)


class _Call:
    def __init__(self, p):
        self.p = p
        self.actions = []
        self.interrupts = []
        self.steps = []
        self.retries = 0
        self.amd = None
        self.verified = False
        self.transferred_to = None
        self.outcome = None
        self.ended_at = None
        self.hung_up_by = None
        self.connected = False
        self.state = "pre"
        self.timer = None            # (deadline, kind)
        self.prompt = None           # (id, start)
        self.step_retries = 0
        self.wrong_pins = 0
        self.keys = ""
        self.target = None
        self.planned = None          # outcome planned for a closing prompt
        self.last_t = None

    # ---- helpers -----------------------------------------------------
    def step(self, name):
        if not self.steps or self.steps[-1] != name:
            self.steps.append(name)

    def say(self, t, prompt):
        self.actions.append({"t": _r(t), "do": "say", "prompt": prompt})
        self.prompt = (prompt, t)

    def prompt_end(self):
        return self.prompt[1] + self.p["prompt_len"]

    def listen(self, t, prompt):
        self.say(t, prompt)
        self.timer = (_r(t + self.p["prompt_len"] + self.p["no_input"]), "noinput")

    def playing(self, t):
        return self.prompt is not None and t < self.prompt_end()

    def finish(self, t, outcome, by):
        self.outcome = outcome
        self.ended_at = _r(t)
        self.hung_up_by = by
        self.state = "done"
        self.timer = None

    def agent_hangup(self, t, outcome):
        self.actions.append({"t": _r(t), "do": "hangup"})
        self.finish(t, outcome, "agent")

    def close(self, t, prompt, outcome):
        self.say(t, prompt)
        self.state = "closing"
        self.planned = outcome
        self.timer = (_r(t + self.p["prompt_len"]), "hangup")

    def transfer(self, t, to):
        self.actions.append({"t": _r(t), "do": "transfer", "to": to})
        self.target = to
        self.state = "transfer_pending"
        self.prompt = None
        self.timer = (_r(t + self.p["transfer_timeout"]), "transfer_timeout")

    def handoff(self, t, to):
        self.step("transfer")
        self.say(t, "transfer_notice")
        self.state = "transfer_notice"
        self.target = to
        self.timer = (_r(t + self.p["prompt_len"]), "do_transfer")

    def transfer_failed(self, t):
        if self.target != "front_desk":
            self.transfer(t, "front_desk")
        else:
            self.close(t, "transfer_failed", "transfer_failed")

    def start_human(self, t):
        self.step("verify")
        self.state = "verify"
        self.step_retries = 0
        self.listen(t, "greet_verify")

    def start_machine(self, t):
        self.step("vm")
        if not self.p["leave_voicemail"]:
            self.agent_hangup(t, "voicemail_skipped")
            return
        self.state = "wait_beep"
        self.timer = (_r(t + self.p["beep_timeout"]), "beep")

    def leave_vm(self, t):
        self.say(t, "voicemail")
        self.state = "vm_playing"
        self.timer = (_r(t + self.p["vm_len"]), "vm_done")

    def fail(self, t):
        """Silence or no match in a listening step."""
        if self.step_retries < self.p["max_retries"]:
            self.step_retries += 1
            self.retries += 1
            if self.state == "verify":
                self.keys = ""
                self.listen(t, "retry_verify")
            else:
                self.state = "menu"
                self.step("menu")
                self.listen(t, "retry_menu")
        else:
            self.handoff(t, "front_desk")

    def to_menu(self, t):
        self.state = "menu"
        self.step("menu")
        self.listen(t, "menu")

    # ---- time --------------------------------------------------------
    def advance(self, now, inclusive):
        while self.timer is not None and self.state != "done":
            deadline, kind = self.timer
            due = deadline <= now if (inclusive or kind in AGENT_TIMERS) else deadline < now
            if not due:
                break
            self.timer = None
            self.fire(deadline, kind)

    def fire(self, t, kind):
        if kind == "amd":
            self.amd = "unknown"
            self.start_human(t)
        elif kind == "beep":
            self.leave_vm(t)
        elif kind == "vm_done":
            self.agent_hangup(t, "voicemail_left")
        elif kind == "noinput":
            # SPEC: "On silence (no_input after a prompt) ... re-prompt" --
            # this holds after ``hours`` (step anything_else) too.
            self.fail(t)
        elif kind == "do_transfer":
            self.transfer(t, self.target)
        elif kind == "transfer_timeout":
            self.transfer_failed(t)
        elif kind == "hangup":
            self.agent_hangup(t, self.planned)

    # ---- events ------------------------------------------------------
    def event(self, ev):
        t = ev["t"]
        kind = ev["type"]
        if kind == "end":
            self.advance(t, inclusive=True)
            if self.state != "done":
                self.finish(t, "no_answer" if not self.connected else "incomplete", None)
            return
        self.advance(t, inclusive=False)
        if self.state == "done":
            return
        if kind == "transfer" and self.state != "transfer_pending":
            return
        if kind == "connect":
            self.connected = True
            self.state = "detect"
            self.step("detect")
            self.timer = (_r(t + self.p["amd_timeout"]), "amd")
        elif kind == "hangup":
            self.on_hangup(t)
        elif kind == "amd":
            if self.state == "detect":
                self.amd = ev["result"]
                if ev["result"] == "machine":
                    self.start_machine(t)
                else:
                    self.start_human(t)
        elif kind == "beep":
            if self.state == "wait_beep":
                self.timer = None
                self.leave_vm(t)
        elif kind == "transfer":
            # stray transfers were rejected during validation
            self.timer = None
            if ev["status"] == "answered":
                self.transferred_to = self.target
                self.finish(t, "transferred", None)
            else:
                self.transfer_failed(t)
        elif kind in ("user", "dtmf"):
            self.on_input(t, ev)

    def on_hangup(self, t):
        if self.state == "pre":
            self.finish(t, "no_answer", "caller")
        elif self.state in ("wait_beep", "vm_playing"):
            self.finish(t, "no_answer", "caller")
        elif self.state == "closing":
            self.finish(t, self.planned, "caller")
        else:
            self.finish(t, "abandoned", "caller")

    def on_input(self, t, ev):
        is_key = ev["type"] == "dtmf"
        text = "" if is_key else ev["text"]
        low = (not is_key) and ev.get("conf") is not None and ev["conf"] < self.p["min_conf"]
        filler = (not is_key) and _is_filler(text)

        if self.state == "detect":
            # SPEC: "if the person speaks first, they're human" -- any speech
            # counts here; the filler / low-confidence carve-out is only about
            # interrupting prompts, and none is playing during detection.
            self.timer = None
            self.amd = "human"
            self.start_human(t)
            return
        if self.state not in ("verify", "menu", "anything_else"):
            return  # machine flow, notices, closing prompts: input ignored
        if self.playing(t):
            if low or filler or self.prompt[0] not in INTERRUPTIBLE:
                return
            self.interrupts.append({"t": _r(t), "prompt": self.prompt[0]})
            self.prompt = (self.prompt[0], t - self.p["prompt_len"])  # cut short
        if filler:
            return
        if self.state == "verify":
            self.on_verify(t, ev, is_key, text, low)
        else:
            self.on_menu(t, ev, is_key, text, low)

    def pin_attempt(self, t, digits):
        self.keys = ""
        if digits == self.p["pin"]:
            self.verified = True
            self.step_retries = 0
            self.to_menu(t)
            return
        self.wrong_pins += 1
        if self.wrong_pins >= 3:
            self.close(t, "goodbye", "verify_failed")
        else:
            self.retries += 1
            self.listen(t, "retry_verify")

    def on_verify(self, t, ev, is_key, text, low):
        if is_key:
            d = ev["digit"]
            if d == "*":
                self.keys = ""
            elif d == "#":
                if self.keys:
                    self.pin_attempt(t, self.keys)
                    return
                self.fail(t)
                return
            else:
                self.keys += d
                if len(self.keys) >= 4:
                    self.pin_attempt(t, self.keys)
                    return
            # a key press restarts the silence timer
            end = self.prompt_end() if self.playing(t) else t
            self.timer = (_r(end + self.p["no_input"]), "noinput")
            return
        if low:
            self.fail(t)
            return
        digits = _digits(text)
        if digits:
            self.pin_attempt(t, digits)
        else:
            self.fail(t)

    def on_menu(self, t, ev, is_key, text, low):
        if is_key:
            choice = MENU_KEYS.get(ev["digit"])
        elif low:
            choice = None
        else:
            choice = _menu_choice(text)
        if choice is None and self.state == "anything_else" and not is_key and not low:
            toks = set(tok.replace("'", "") for tok in _tokens(text))
            if toks & YES_WORDS and not toks & NO_WORDS:
                self.step_retries = 0
                self.to_menu(t)
                return
            if toks & NO_WORDS:
                self.close(t, "goodbye", "completed")
                return
        if choice is None:
            self.fail(t)
        elif choice == "hours":
            self.state = "anything_else"
            self.step("anything_else")
            self.step_retries = 0
            self.listen(t, "hours")
        else:
            self.handoff(t, QUEUES[choice])


def _parse(raw, lineno, errors):
    """Return an event dict, or None after recording an error / skipping."""
    if not isinstance(raw, str):
        errors.append((lineno, "bad_json"))
        return None
    s = raw.strip()
    if not s or s.startswith("#"):
        return None
    try:
        ev = json.loads(s)
    except (ValueError, RecursionError):
        errors.append((lineno, "bad_json"))
        return None
    if not isinstance(ev, dict):
        errors.append((lineno, "bad_json"))
        return None
    t = ev.get("t")
    if not _num(t) or t < 0:
        errors.append((lineno, "bad_t"))
        return None
    kind = ev.get("type")
    if not isinstance(kind, str) or kind not in EVENT_TYPES:
        errors.append((lineno, "bad_type"))
        return None
    ok = True
    if kind == "amd":
        ok = isinstance(ev.get("result"), str) and ev["result"] in AMD_RESULTS
    elif kind == "user":
        ok = isinstance(ev.get("text"), str)
        if ok and "conf" in ev and ev["conf"] is not None:
            ok = _num(ev["conf"]) and 0 <= ev["conf"] <= 1
    elif kind == "dtmf":
        d = ev.get("digit")
        if _num(d) and not isinstance(d, float) and 0 <= d <= 9:
            d = str(d)
        ok = isinstance(d, str) and len(d) == 1 and d in DTMF_KEYS
        if ok:
            ev = dict(ev, digit=d)
    elif kind == "transfer":
        ok = isinstance(ev.get("status"), str) and ev["status"] in TRANSFER_STATUSES
    if not ok:
        errors.append((lineno, "bad_field"))
        return None
    return dict(ev, t=float(t))


def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict:
    params = dict(amd_timeout=amd_timeout, beep_timeout=beep_timeout, no_input=no_input,
                  max_retries=max_retries, min_conf=min_conf, prompt_len=prompt_len,
                  vm_len=vm_len, transfer_timeout=transfer_timeout, pin=str(pin),
                  leave_voicemail=leave_voicemail)
    call = _Call(params)
    errors = []
    ended = False
    last_t = None
    if lines is None:
        lines = []
    elif isinstance(lines, str):
        lines = lines.splitlines()
    for lineno, raw in enumerate(lines, start=1):
        try:
            ev = _parse(raw, lineno, errors)
        except Exception:  # never crash on a line
            errors.append((lineno, "bad_json"))
            continue
        if ev is None:
            continue
        kind, t = ev["type"], ev["t"]
        if ended:
            errors.append((lineno, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((lineno, "out_of_order"))
            continue
        if kind == "connect" and call.connected:
            errors.append((lineno, "dup_connect"))
            continue
        if not call.connected and kind not in ("connect", "hangup", "end"):
            errors.append((lineno, "before_connect"))
            continue
        if kind == "transfer":
            # judge against the state after timers due before this event
            probe = copy.deepcopy(call)
            probe.advance(t, inclusive=False)
            if probe.state != "transfer_pending":
                errors.append((lineno, "stray_transfer"))
                continue
        last_t = t
        if kind == "end":
            ended = True
        call.event(ev)

    if call.state != "done":
        if last_t is not None:
            call.advance(last_t, inclusive=False)
        if call.state != "done":
            call.finish(last_t if last_t is not None else 0.0,
                        "incomplete" if call.connected else "no_answer", None)
            if last_t is None:
                call.ended_at = None

    return {
        "outcome": call.outcome,
        "ended_at": call.ended_at,
        "hung_up_by": call.hung_up_by,
        "amd": call.amd,
        "verified": call.verified,
        "transferred_to": call.transferred_to,
        "steps": list(call.steps),
        "actions": call.actions,
        "interrupts": call.interrupts,
        "retries": call.retries,
        "errors": errors,
    }


def _fmt_t(x):
    return "-" if x is None else "%.3f" % x


def summary(result: dict) -> str:
    r = result or {}
    outcome = r.get("outcome") or "-"
    if r.get("transferred_to"):
        outcome += " -> " + str(r["transferred_to"])
    errors = r.get("errors") or []
    out = [
        "CALL SUMMARY",
        "outcome: " + outcome,
        "amd: %s  verified: %s  retries: %d  interrupts: %d  errors: %d" % (
            r.get("amd") or "-", "yes" if r.get("verified") else "no",
            r.get("retries") or 0, len(r.get("interrupts") or []), len(errors)),
        "ended: %s  by: %s" % (_fmt_t(r.get("ended_at")), r.get("hung_up_by") or "-"),
        "     t  action    detail",
    ]
    for a in r.get("actions") or []:
        do = a.get("do", "")
        detail = a.get("prompt") if do == "say" else a.get("to") if do == "transfer" else ""
        out.append(("%6.3f  %-8s  %s" % (a.get("t", 0.0), do, detail or "")).rstrip())
    if errors:
        out.append("errors:")
        for lineno, code in errors:
            out.append("  line %d: %s" % (lineno, code))
    return "\n".join(out)
