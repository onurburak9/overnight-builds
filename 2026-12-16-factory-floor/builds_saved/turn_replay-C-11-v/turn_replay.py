"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

For each user turn it reports when the agent decided the user had finished
(``reply_at``), when the user stopped speaking (``user_end``), when the user
first heard agent audio after that (``first_audio``) and the latency between
the two, plus tool time and interrupts.

Design decisions (the brief leaves these open):

* Line numbers are 1-based and count every input line, blanks and comments
  included. A leading UTF-8 BOM is ignored. Each bad line gets exactly one
  error code, checked in this order: bad_json, bad_t, bad_type,
  bad_field / bad_config (including a config that breaks the settings
  ordering), after_end, out_of_order, stray_tool / bad_tool. A rejected line
  has no effect. Numbers too large for a float are rejected, never raised.
* ``t`` must be a finite, non-negative number (not a bool). Equal times are
  in order; a time lower than the last accepted event is ``out_of_order``.
* Utterance: opens at ``vad`` speaking=true and stays open (across pauses
  where speech resumes) until it becomes a turn or is discarded. Transcripts
  belong to the open utterance, including late ones that arrive after the
  user stopped speaking; a transcript with no open utterance is ignored.
* End-of-turn: when the user stops speaking a reply deadline is set from
  ``user_end``: ``min_silence`` if the latest transcript is a final that
  looks finished (ends in ``.``, ``?``, ``!`` or the full-width forms,
  ignoring closing quotes/brackets; a trailing ``...``/``…`` does not count);
  ``slow_silence`` if there is a final that does not (or a newer partial
  follows the last final); ``max_wait`` if there are only partials. With no
  transcript at all there is no deadline yet. The deadline is recomputed
  whenever a transcript or config arrives; if the new deadline is already
  past, the reply fires at that event's time. Speech resuming before the
  deadline cancels it and the utterance continues. An event at exactly the
  deadline sees the reply fired first.
* Turn text is the final transcripts joined by single spaces, plus a partial
  newer than the last final (or the last partial alone when there is no
  final).
* An utterance that overlapped agent audio, did not interrupt and contains
  only backchannel words ("yeah", "ok", "mm-hmm", ...) is discarded when its
  deadline comes and does not make a turn. Real speech always makes a turn.
* Interrupt: (a) an overlap of user speech and agent audio reaches
  ``interrupt_min`` seconds (``at`` = overlap start + interrupt_min, or the
  time of a config event that makes it already due), at most one per
  overlap; or (b) a transcript with a non-backchannel word arrives for an
  utterance after it started overlapping agent audio, even if the overlap
  has ended, and that overlap has not already produced an interrupt (``at``
  = the transcript's time). ``turn`` is the latest turn (or None before any
  turn), and that turn is marked ``interrupted``.
* Latency: ``first_audio`` is the start of agent audio that the user hears
  after ``user_end``: audio already playing at ``reply_at`` that started at
  or after ``user_end``, otherwise the next audio start. Only the latest
  turn receives audio; a turn superseded before any audio keeps None.
* Tools: a ``start`` for a tool already running is ``bad_tool``; an ``end``
  for a tool not running is ``stray_tool``; a missing/blank name or a phase
  other than "start"/"end" is ``bad_field``, like any other malformed field.
  A run counts toward the latest turn at its start (none before the first
  turn); ``tools`` lists the names in start order. Runs still open at
  ``end`` are closed at the end time; with no ``end`` event they are closed
  at the last accepted event's time.
* ``config`` may set any of the four settings to finite numbers > 0 (not
  bools), with min_silence <= slow_silence <= max_wait after applying; any
  other key, a bad value or a broken ordering rejects the whole event as
  ``bad_config``.
* After ``end``, pending timers fire only if they are <= the end time. With
  no ``end`` event the log is assumed to continue unchanged, so pending
  timers (reply deadlines and overlap interrupts) still fire at EOF.
* Times in the result are floats rounded to 6 decimals.
* Invalid keyword arguments to ``replay`` raise ValueError (programmer error,
  not log content).
* ``report``: percentiles are nearest-rank; columns widen if a value does not
  fit; control characters in text are shown as spaces.
"""

import json
import math

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
BACKCHANNEL = {
    "yeah", "yes", "yep", "yup", "ya", "ok", "okay", "k", "uh", "huh",
    "uh-huh", "uhhuh", "mhm", "mm", "mmm", "hmm", "hm", "right", "sure",
    "alright", "cool", "ah", "oh", "um", "uhm", "erm",
    "mm-hmm", "mmhmm", "mhmm", "mm-hm", "mmhm", "m-hm",
}
_STRIP = ".,!?;:\"'()[]{}…。？！、，“”‘’«»"
_CLOSERS = "\"')]}”’»"
_FINISHED = (".", "?", "!", "。", "？", "！")
_DECIMALS = 6


def _r(x):
    return None if x is None else float(round(x, _DECIMALS))


def _is_num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:
        return False


def _parse_int(s):
    try:
        return int(s)
    except ValueError:      # beyond Python's int digit limit
        return math.inf


def _words(text):
    out = []
    for raw in text.lower().split():
        w = raw.strip(_STRIP)
        if w:
            out.append(w)
    return out


def _is_real_speech(text, partial=False):
    for w in _words(text):
        if w in BACKCHANNEL:
            continue
        if partial and any(b.startswith(w) for b in BACKCHANNEL):
            continue        # may be the start of a backchannel word
        return True
    return False


def _looks_finished(text):
    s = text.rstrip().rstrip(_CLOSERS).rstrip()
    if s.endswith("...") or s.endswith("…"):
        return False
    return s.endswith(_FINISHED)


def _valid_settings(s):
    return (all(_is_num(s[k]) and s[k] > 0 for k in SETTINGS)
            and s["min_silence"] <= s["slow_silence"] <= s["max_wait"])


def _parse(line):
    """Return (event, None) or (None, code)."""
    try:
        ev = json.loads(line, parse_int=_parse_int)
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
        # user speech / utterance state
        self.speaking = False
        self.utt_open = False
        self.utt_overlapped = False
        self.utt_interrupted = False
        self.utt_real = False
        self.ov_pending = False     # an overlap in this utterance not yet interrupted
        self.finals = []
        self.partial = None         # partial newer than the last final
        self.user_end = None        # set while waiting in silence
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
            if self.partial is None and _looks_finished(self.finals[-1]):
                wait = self.s["min_silence"]
            else:
                wait = self.s["slow_silence"]
        else:
            wait = self.s["max_wait"]
        return self.user_end + wait

    def _overlap_due(self):
        if self.ov_start is None or self.ov_done:
            return None
        return self.ov_start + self.s["interrupt_min"]

    def _latest_turn(self):
        return self.turns[-1] if self.turns else None

    def _close_utterance(self):
        self.utt_open = False
        self.utt_overlapped = False
        self.utt_interrupted = False
        self.utt_real = False
        self.ov_pending = False
        self.finals = []
        self.partial = None
        self.user_end = None

    def _resolve(self, at):
        if self.utt_overlapped and not self.utt_interrupted and not self.utt_real:
            # backchannel over the agent: not a turn
            self._close_utterance()
            return
        parts = [f.strip() for f in self.finals if f.strip()]
        if self.partial is not None and self.partial.strip():
            parts.append(self.partial.strip())
        turn = {
            "n": len(self.turns) + 1,
            "text": " ".join(parts),
            "reply_at": at,
            "user_end": self.user_end,
            "first_audio": None,
            "latency": None,
            "tools": [],
            "tool_time": 0.0,
            "interrupted": False,
        }
        if self.playing and self.play_start is not None and self.play_start >= self.user_end:
            turn["first_audio"] = self.play_start
            turn["latency"] = self.play_start - self.user_end
        self.turns.append(turn)
        self._close_utterance()

    def _interrupt(self, at):
        if self.ov_start is not None:
            self.ov_done = True
        self.ov_pending = False
        self.utt_interrupted = True
        turn = self._latest_turn()
        if turn is not None:
            turn["interrupted"] = True
        self.interrupts.append({"at": at, "turn": turn["n"] if turn else None})

    def _advance(self, t):
        """Fire timers due at or before t, in time order."""
        while True:
            d = self._deadline()
            o = self._overlap_due()
            due = [x for x in (d, o) if x is not None and x <= t]
            if not due:
                return
            if o is not None and o in due and (d is None or d not in due or o <= d):
                self._interrupt(o)
            else:
                self._resolve(d)

    def _recheck_now(self, t):
        """After a state change, fire timers that are already past at t."""
        o = self._overlap_due()
        if o is not None and o <= t:
            self._interrupt(t)
        d = self._deadline()
        if d is not None and d <= t:
            self._resolve(t)

    def _start_overlap(self, t):
        if self.speaking and self.playing and self.ov_start is None:
            self.ov_start = t
            self.ov_done = False
            self.utt_overlapped = True
            self.ov_pending = True

    def _stop_overlap(self):
        self.ov_start = None
        self.ov_done = False

    # ----- event handlers ------------------------------------------------
    def feed(self, lineno, ev):
        t = ev["t"]
        typ = ev["type"]
        if typ == "config":
            new = dict(self.s)
            for k in SETTINGS:
                if k in ev:
                    new[k] = ev[k]
            if not _valid_settings(new):
                self.errors.append((lineno, "bad_config"))
                return
        if self.end is not None:
            self.errors.append((lineno, "after_end"))
            return
        if self.last_t is not None and t < self.last_t:
            self.errors.append((lineno, "out_of_order"))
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
            if not self.utt_open:
                self._close_utterance()
                self.utt_open = True
            self.user_end = None
            self._start_overlap(t)
        else:
            if not self.speaking:
                return
            self.speaking = False
            self._stop_overlap()
            self.user_end = t
            self._recheck_now(t)

    def _on_stt(self, t, ev):
        if not self.utt_open:
            return          # no utterance to attach to (late or stray)
        text = ev["text"]
        final = ev["final"]
        if final:
            if text.strip():
                self.finals.append(text)
            self.partial = None
        elif text.strip():
            self.partial = text
        if _is_real_speech(text, partial=not final):
            self.utt_real = True
            if self.ov_pending:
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

    def _close_tools(self, t):
        for start, turn in self.open_tools.values():
            if turn is not None:
                turn["tool_time"] += t - start
        self.open_tools = {}

    def _on_end(self, t, ev):
        self.end = t
        self._close_tools(t)

    def finish(self):
        if self.end is None:
            if self.last_t is not None:
                self._close_tools(self.last_t)
            # no end marker: the log is assumed to continue unchanged
            self._advance(math.inf)
        for turn in self.turns:
            for k in ("reply_at", "user_end", "first_audio", "latency", "tool_time"):
                turn[k] = _r(turn[k])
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
        stripped = line.lstrip("\ufeff").strip()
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


def _num(x):
    return "-" if x is None else f"{x:.3f}"


def _clean(text):
    return "".join(" " if (c.isspace() or not c.isprintable()) else c for c in str(text))


def report(result: dict) -> str:
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    rows = []
    for i, tr in enumerate(turns, start=1):
        rows.append((
            str(tr.get("n", i)),
            _num(tr.get("reply_at")),
            _num(tr.get("latency")),
            _num(tr.get("tool_time") or 0.0),
            "yes" if tr.get("interrupted") else "no",
            _clean(tr.get("text", "")),
        ))
    heads = ("#", "reply_at", "latency", "tools")
    widths = [max([[2, 8, 7, 5][c]] + [len(r[c]) for r in rows]) for c in range(4)]
    out = [
        "TURN REPORT",
        f"turns: {len(turns)}  interrupts: {len(interrupts)}  errors: {len(errors)}",
        "  ".join(h.rjust(w) for h, w in zip(heads, widths)) + "  int  text",
    ]
    for r in rows:
        cells = "  ".join(r[c].rjust(widths[c]) for c in range(4))
        out.append(f"{cells}  {r[4]:<3}  {r[5]}".rstrip())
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
