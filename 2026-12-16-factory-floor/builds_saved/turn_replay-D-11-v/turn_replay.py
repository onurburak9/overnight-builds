"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

For each user turn it reports when the agent decided the user had finished
(``reply_at``), when the user stopped speaking (``user_end``), when agent
audio first played after that decision (``first_audio``) and the latency
between the two, plus tool time and interrupts.

Design decisions (the brief leaves these open):

* Line numbers are 1-based and count every input line, blanks and comments
  included. Each bad line gets exactly one error code, checked in this order:
  bad_json, bad_t, bad_type, bad_field / bad_config, after_end,
  out_of_order, stray_tool / bad_tool. A rejected line has no effect.
* ``t`` must be a finite, non-negative number (not a bool). Equal times are
  in order; a time lower than the last accepted event is ``out_of_order``.
* End-of-turn: when the user stops speaking (vad false) a reply deadline is
  set from ``user_end``: ``min_silence`` if the last final transcript ends in
  ``.``, ``?`` or ``!``; ``slow_silence`` if there is a final that does not;
  ``max_wait`` if there are only partials. With no transcript at all there is
  no turn. The deadline is recomputed whenever a transcript or config arrives
  during the silence; if the new deadline is already past, the reply fires at
  that event's time. Speech resuming before the deadline cancels it and the
  turn continues. An event at exactly the deadline sees the reply fired first.
* Turn text is the final transcripts joined by single spaces, or the last
  partial when there is no final.
* An utterance that overlaps agent audio without becoming an interrupt (a
  short backchannel such as "yeah") is discarded and does not make a turn.
* Interrupt: while the user speaks and agent audio plays, either the overlap
  reaches ``interrupt_min`` seconds (``at`` = overlap start + interrupt_min),
  or a transcript arrives containing a word that is not a backchannel
  (``at`` = that transcript's time), whichever comes first; at most one per
  overlap. A transcript that arrives after such a segment's vad false (STT
  lag) but before speech resumes also counts if it is real speech; that
  segment then becomes a turn with ``user_end`` at its vad false. ``turn`` is the latest turn (or None before any turn), and that
  turn is marked ``interrupted``.
* Tools: a ``start`` for a tool already running is ``bad_tool``; an ``end``
  for a tool not running is ``stray_tool``. A run counts toward the latest
  turn at its start (none before the first turn); ``tools`` lists the names
  in start order. Runs still open at ``end`` are closed at the end time; runs
  still open with no ``end`` event are not counted.
* ``config`` may set any of the four settings to finite numbers > 0 (not
  bools), with min_silence <= slow_silence <= max_wait after applying; any
  other key, a bad value or a broken ordering rejects the whole event as
  ``bad_config``.
* After ``end``, a pending deadline fires only if it is <= the end time. With
  no ``end`` event, a pending deadline still fires at EOF.
* Times in the result are rounded to 6 decimals.
"""

import json
import math

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
BACKCHANNEL = {
    "yeah", "yes", "yep", "yup", "ya", "ok", "okay", "k", "uh", "huh",
    "uh-huh", "uhhuh", "mhm", "mm", "mmm", "hmm", "hm", "right", "sure",
    "alright", "cool", "ah", "oh", "um", "uhm", "erm",
}
_DECIMALS = 6


def _r(x):
    return None if x is None else round(x, _DECIMALS)


def _is_num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:   # int too large for a float
        return False


def _is_real_speech(text):
    words = []
    for raw in text.lower().split():
        w = raw.strip(".,!?;:\"'()[]")
        if w:
            words.append(w)
    return any(w not in BACKCHANNEL for w in words)


def _valid_settings(s):
    return (all(_is_num(s[k]) and s[k] > 0 for k in SETTINGS)
            and s["min_silence"] <= s["slow_silence"] <= s["max_wait"])


def _parse(line):
    """Return (event, None) or (None, code)."""
    try:
        ev = json.loads(line)
    except (ValueError, TypeError, RecursionError):
        return None, "bad_json"
    if not isinstance(ev, dict):
        return None, "bad_json"
    t = ev.get("t")
    if not _is_num(t) or t < 0:
        return None, "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in TYPES:
        return None, "bad_type"
    if typ == "vad":
        if not isinstance(ev.get("speaking"), bool):
            return None, "bad_field"
    elif typ == "stt":
        if not isinstance(ev.get("text"), str) or not isinstance(ev.get("final"), bool):
            return None, "bad_field"
    elif typ == "agent_audio":
        if not isinstance(ev.get("playing"), bool):
            return None, "bad_field"
    elif typ == "tool":
        name = ev.get("name")
        if not isinstance(name, str) or not name.strip() or ev.get("phase") not in ("start", "end"):
            return None, "bad_field"
    elif typ == "config":
        keys = [k for k in ev if k not in ("t", "type")]
        if not keys or any(k not in SETTINGS for k in keys):
            return None, "bad_config"
        if any(not _is_num(ev[k]) or ev[k] <= 0 for k in keys):
            return None, "bad_config"
    return ev, None


class _Replay:
    def __init__(self, settings):
        self.s = dict(settings)
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None
        self.last_t = None
        # user speech state
        self.speaking = False
        self.seg_start = None
        self.seg_overlapped = False
        self.seg_interrupted = False
        self.finals = []
        self.partial = None
        self.user_end = None        # set while waiting in silence
        self.bc_end = None          # end of an overlapped, not-yet-interrupting segment
        # agent audio state
        self.playing = False
        self.play_start = None
        # overlap episode
        self.ov_start = None
        self.ov_done = False
        # tools
        self.open_tools = {}        # name -> (start_t, turn or None)

    # ----- helpers -------------------------------------------------------
    def _has_text(self):
        return bool(self.finals) or self.partial is not None

    def _deadline(self):
        if self.speaking or self.user_end is None or not self._has_text():
            return None
        if self.finals:
            last = self.finals[-1].rstrip()
            wait = self.s["min_silence"] if last[-1:] in (".", "?", "!") else self.s["slow_silence"]
        else:
            wait = self.s["max_wait"]
        return self.user_end + wait

    def _overlap_due(self):
        if self.ov_start is None or self.ov_done:
            return None
        return self.ov_start + self.s["interrupt_min"]

    def _latest_turn(self):
        return self.turns[-1] if self.turns else None

    def _reset_utterance(self):
        self.finals = []
        self.partial = None
        self.user_end = None

    def _fire(self, at):
        text = " ".join(f.strip() for f in self.finals if f.strip())
        if not text and self.partial is not None:
            text = self.partial.strip()
        self.turns.append({
            "n": len(self.turns) + 1,
            "text": text,
            "reply_at": at,
            "user_end": self.user_end,
            "first_audio": None,
            "latency": None,
            "tools": [],
            "tool_time": 0.0,
            "interrupted": False,
        })
        self._reset_utterance()

    def _interrupt(self, at):
        self.ov_done = True
        self.seg_interrupted = True
        turn = self._latest_turn()
        if turn is not None:
            turn["interrupted"] = True
        self.interrupts.append({"at": at, "turn": turn["n"] if turn else None})

    def _advance(self, t, inclusive=True):
        """Fire timers due at or before t, in time order."""
        while True:
            d = self._deadline()
            o = self._overlap_due()
            due = [x for x in (d, o) if x is not None and (x <= t if inclusive else x < t)]
            if not due:
                return
            if o is not None and o in due and (d is None or d not in due or o <= d):
                self._interrupt(o)
            else:
                self._fire(d)

    def _recheck_now(self, t):
        """After a state change, fire a deadline that is already past at t."""
        d = self._deadline()
        if d is not None and d <= t:
            self._fire(t)

    def _start_overlap(self, t):
        if self.speaking and self.playing and self.ov_start is None:
            self.ov_start = t
            self.ov_done = False
            self.seg_overlapped = True

    def _stop_overlap(self):
        self.ov_start = None
        self.ov_done = False

    # ----- event handlers ------------------------------------------------
    def feed(self, lineno, ev):
        t = ev["t"]
        typ = ev["type"]
        if self.end is not None:
            self.errors.append((lineno, "after_end"))
            return
        if self.last_t is not None and t < self.last_t:
            self.errors.append((lineno, "out_of_order"))
            return
        if typ == "config":
            new = dict(self.s)
            for k in SETTINGS:
                if k in ev:
                    new[k] = ev[k]
            if not _valid_settings(new):
                self.errors.append((lineno, "bad_config"))
                return
        if typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start" and name in self.open_tools:
                self.errors.append((lineno, "bad_tool"))
                return
            if ev["phase"] == "end" and name not in self.open_tools:
                self.errors.append((lineno, "stray_tool"))
                return
        self.last_t = t
        self._advance(t)
        getattr(self, "_on_" + typ)(t, ev)

    def _on_vad(self, t, ev):
        if ev["speaking"]:
            if self.speaking:
                return
            self.speaking = True
            self.seg_start = t
            self.seg_overlapped = False
            self.seg_interrupted = False
            self.user_end = None
            self.bc_end = None
            self._start_overlap(t)
        else:
            if not self.speaking:
                return
            self.speaking = False
            self._stop_overlap()
            if self.seg_overlapped and not self.seg_interrupted:
                # backchannel over the agent so far: not a turn, but its
                # transcript may still arrive late (STT lag) and be real speech
                self._reset_utterance()
                self.bc_end = t
                return
            self.user_end = t
            self._recheck_now(t)

    def _on_stt(self, t, ev):
        text = ev["text"]
        if self.bc_end is not None and not self.speaking:
            # late transcript of speech said over the agent
            if not _is_real_speech(text):
                return
            self._interrupt(t)
            self.user_end = self.bc_end
            self.bc_end = None
        if ev["final"]:
            if text.strip():
                self.finals.append(text)
            self.partial = None
        else:
            self.partial = text if text.strip() else self.partial
        if (self.ov_start is not None and not self.ov_done
                and _is_real_speech(text)):
            self._interrupt(t)
        self._recheck_now(t)

    def _on_agent_audio(self, t, ev):
        if ev["playing"]:
            if self.playing:
                return
            self.playing = True
            self.play_start = t
            turn = self._latest_turn()
            if turn is not None and turn["first_audio"] is None and turn["reply_at"] <= t:
                turn["first_audio"] = t
                turn["latency"] = t - turn["user_end"]
            self._start_overlap(t)
        else:
            if not self.playing:
                return
            self.playing = False
            self._stop_overlap()

    def _on_tool(self, t, ev):
        name = ev["name"]
        if ev["phase"] == "start":
            turn = self._latest_turn()
            self.open_tools[name] = (t, turn)
            if turn is not None:
                turn["tools"].append(name)
        else:
            start, turn = self.open_tools.pop(name)
            if turn is not None:
                turn["tool_time"] += t - start

    def _on_config(self, t, ev):
        for k in SETTINGS:
            if k in ev:
                self.s[k] = ev[k]
        self._recheck_now(t)

    def _on_end(self, t, ev):
        self.end = t
        for name, (start, turn) in self.open_tools.items():
            if turn is not None:
                turn["tool_time"] += t - start
        self.open_tools = {}

    def finish(self):
        if self.end is None:
            # no end marker: pending timers still fire
            self._advance(math.inf)
        for turn in self.turns:
            for k in ("reply_at", "user_end", "first_audio", "tool_time"):
                turn[k] = _r(turn[k])
            if turn["first_audio"] is not None:
                # latency is first_audio - user_end of the returned values
                turn["latency"] = _r(turn["first_audio"] - turn["user_end"])
        for it in self.interrupts:
            it["at"] = _r(it["at"])
        return {
            "turns": self.turns,
            "interrupts": self.interrupts,
            "errors": self.errors,
            "end": _r(self.end),
        }


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict:
    settings = {
        "min_silence": min_silence,
        "slow_silence": slow_silence,
        "max_wait": max_wait,
        "interrupt_min": interrupt_min,
    }
    if not _valid_settings(settings):
        raise ValueError("invalid settings")
    rp = _Replay(settings)
    for i, line in enumerate(lines or [], start=1):
        if not isinstance(line, str):
            rp.errors.append((i, "bad_json"))
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        ev, code = _parse(stripped)
        if code is not None:
            rp.errors.append((i, code))
            continue
        rp.feed(i, ev)
    return rp.finish()


def _pct(values, p):
    s = sorted(values)
    k = max(1, math.ceil(p * len(s)))
    return s[k - 1]


def _f(x, width):
    return "-".rjust(width) if x is None else f"{x:{width}.3f}"


def report(result: dict) -> str:
    turns = result.get("turns", [])
    interrupts = result.get("interrupts", [])
    errors = result.get("errors", [])
    out = [
        "TURN REPORT",
        f"turns: {len(turns)}  interrupts: {len(interrupts)}  errors: {len(errors)}",
        " #  reply_at  latency  tools  int  text",
    ]
    for tr in turns:
        out.append(
            f"{tr['n']:>2}  {_f(tr.get('reply_at'), 8)}  {_f(tr.get('latency'), 7)}  "
            f"{_f(tr.get('tool_time') or 0.0, 5)}  {'yes' if tr.get('interrupted') else 'no':<3}  "
            f"{tr.get('text', '')}".rstrip()
        )
    lats = [tr["latency"] for tr in turns if tr.get("latency") is not None]
    if lats:
        out.append(f"latency p50: {_pct(lats, 0.5):.3f}  p90: {_pct(lats, 0.9):.3f}  "
                   f"max: {max(lats):.3f}")
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append(f"  line {ln}: {code}")
    return "\n".join(out)
