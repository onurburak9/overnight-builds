"""turn_replay: replay a voice agent's JSON Lines event log, turn by turn.

For each user turn it reports when the agent decided the user had finished
(``reply_at``), when the agent's first audio started, the latency the user
experienced, tool time, and whether the user interrupted the agent.

Standard library only. ``replay`` never raises on bad log content; bad lines
are recorded as ``(line_number, code)`` in ``result["errors"]``.
"""

import json
import math

__all__ = ["replay", "report"]

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
EVENT_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
FINISHED_PUNCT = (".", "?", "!")

# Words that count as backchannel ("not something real") while the agent talks.
BACKCHANNEL = frozenset({
    "yeah", "yea", "yes", "yep", "yup", "ok", "okay", "k", "uh-huh", "uhhuh",
    "mhm", "mm", "mmm", "hmm", "hm", "uh", "um", "huh", "right", "sure",
    "ah", "oh",
})


def _is_num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # int too large for a float
        return False


def _r(x):
    return None if x is None else round(float(x), 6)


def _is_real_speech(text):
    words = []
    for raw in text.lower().split():
        w = raw.strip(".,!?;:'\"()[]{}-")
        if w:
            words.append(w)
    return any(w not in BACKCHANNEL for w in words)


class _Replay:
    def __init__(self, settings):
        self.s = dict(settings)
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None
        self.last_t = None
        # user utterance in progress (None when idle)
        self.utt = None
        self.user_speaking = False
        # agent audio
        self.agent_playing = False
        self.segment_interrupted = False
        self.overlap_start = None
        # earliest time a pending interrupt may fire (set by a config change)
        self.overlap_floor = None
        # open tools: name -> (start_t, turn dict)
        self.open_tools = {}

    # ---- helpers -----------------------------------------------------
    def err(self, ln, code):
        self.errors.append((ln, code))

    @property
    def current_turn(self):
        return self.turns[-1] if self.turns else None

    def _deadline(self):
        u = self.utt
        if u is None or self.user_speaking or u["user_end"] is None:
            return None
        if u["last_final"] is None:
            wait = self.s["max_wait"]
        elif u["last_final"].rstrip().endswith(FINISHED_PUNCT):
            wait = self.s["min_silence"]
        else:
            wait = self.s["slow_silence"]
        # Never decide before the event that made this decision possible
        # (a late final or a config change): see FIX_NOTES #3.
        return max(u["user_end"] + wait, u["basis"])

    def _utt_text(self):
        u = self.utt
        if u["finals"]:
            return " ".join(u["finals"])
        return u["partial"] or ""

    def _new_utt(self, t, user_end=None):
        self.utt = {
            "start": t,
            "user_end": user_end,
            "finals": [],
            "last_final": None,
            "partial": None,
            "in_playback": self.agent_playing,
            "interrupted": False,
            "basis": t,
        }

    def _is_backchannel_utt(self):
        """An utterance begun over agent audio that never interrupted and holds
        no real speech: a backchannel, not a turn."""
        u = self.utt
        return (u["in_playback"] and not u["interrupted"]
                and not _is_real_speech(self._utt_text()))

    def _interrupt(self, at):
        turn = self.current_turn
        self.interrupts.append({"at": _r(at), "turn": turn["n"] if turn else None})
        if turn is not None:
            turn["interrupted"] = True
        self.segment_interrupted = True
        self.overlap_start = None
        if self.utt is not None:
            self.utt["interrupted"] = True

    def _update_overlap(self, t):
        if self.user_speaking and self.agent_playing and not self.segment_interrupted:
            if self.overlap_start is None:
                self.overlap_start = t
                self.overlap_floor = None
        else:
            self.overlap_start = None
            self.overlap_floor = None

    def advance(self, t):
        """Fire every timer due at or before time t, in time order."""
        while True:
            cands = []
            d = self._deadline()
            if d is not None and d <= t:
                cands.append((d, 0))
            if self.overlap_start is not None:
                it = self.overlap_start + self.s["interrupt_min"]
                if self.overlap_floor is not None:
                    it = max(it, self.overlap_floor)
                if it <= t:
                    cands.append((it, 1))
            if not cands:
                return
            at, kind = min(cands)
            if kind == 1:
                self._interrupt(at)
            else:
                self._fire_turn(at)

    def _fire_turn(self, at):
        """Close the pending utterance as a turn. ``at`` None means the log
        ended before any reply decision was made."""
        u = self.utt
        self.utt = None
        self.turns.append({
            "n": len(self.turns) + 1,
            "text": "",
            "reply_at": _r(at),
            "user_end": _r(u["user_end"]),
            "first_audio": None,
            "latency": None,
            "tools": [],
            "tool_time": 0.0,
            "interrupted": False,
        })
        self.turns[-1]["text"] = " ".join(u["finals"]) if u["finals"] else (u["partial"] or "")

    # ---- event handlers ----------------------------------------------
    def on_vad(self, ev, t):
        speaking = ev["speaking"]
        if speaking:
            if self.utt is None:
                self._new_utt(t)
            self.user_speaking = True
        else:
            if not self.user_speaking:
                return
            self.user_speaking = False
            u = self.utt
            if u is not None:
                if self._is_backchannel_utt():
                    # Backchannel / short talk-over: not a turn.
                    self.utt = None
                else:
                    u["user_end"] = t
        self._update_overlap(t)

    def on_stt(self, ev, t):
        text = ev["text"].strip()
        if self.utt is None:
            self._new_utt(t, user_end=None if self.user_speaking else t)
        u = self.utt
        u["basis"] = t
        if ev["final"]:
            if text:
                # An empty final adds no words and must not override the
                # last real final's punctuation (FIX_NOTES #7).
                u["finals"].append(text)
                u["last_final"] = text
            u["partial"] = None
        else:
            u["partial"] = text
        if (self.agent_playing and not self.segment_interrupted
                and _is_real_speech(text)):
            self._interrupt(t)
        if (self.utt is u and not self.user_speaking
                and self._is_backchannel_utt()):
            # Transcript-only backchannel over the agent: not a turn.
            self.utt = None

    def on_agent_audio(self, ev, t):
        playing = ev["playing"]
        if playing and not self.agent_playing:
            u = self.utt
            if u is not None and not self.user_speaking and u["user_end"] is not None:
                # The agent answered before our modelled deadline: it had
                # decided by now, so close the turn here (FIX_NOTES #5).
                self._fire_turn(t)
            self.agent_playing = True
            self.segment_interrupted = False
            turn = self.current_turn
            # Audio that starts while a new utterance is still open does not
            # belong to the previous turn.
            if turn is not None and turn["first_audio"] is None and self.utt is None:
                turn["first_audio"] = _r(t)
                turn["latency"] = _r(t - turn["user_end"]) if turn["user_end"] is not None else None
        elif not playing:
            self.agent_playing = False
        self._update_overlap(t)

    def on_tool(self, ev, t, ln):
        name, phase = ev["name"], ev["phase"]
        if phase == "start":
            if name in self.open_tools:
                self.err(ln, "bad_tool")
                return
            turn = self.current_turn
            if turn is None:
                self.err(ln, "stray_tool")
                return
            turn["tools"].append(name)
            self.open_tools[name] = (t, turn)
        else:
            if name not in self.open_tools:
                self.err(ln, "stray_tool")
                return
            start, turn = self.open_tools.pop(name)
            turn["tool_time"] = _r(turn["tool_time"] + (t - start))

    def on_config(self, ev, t, ln):
        new = {}
        for k in SETTINGS:
            if k in ev:
                v = ev[k]
                if not _is_num(v) or v < 0:
                    self.err(ln, "bad_config")
                    return
                new[k] = float(v)
        self.s.update(new)
        if self.utt is not None:
            self.utt["basis"] = max(self.utt["basis"], t)
        if self.overlap_start is not None:
            self.overlap_floor = t

    def _close(self, t):
        """Close the log at time t. Same policy with or without an ``end``
        event (without one, t is the last valid event time):
        - open tools are counted up to t;
        - timers not yet due by t do not fire (no reply / no interrupt);
        - a pending user utterance (finished or still speaking) that is not a
          backchannel is kept as a turn with reply_at None."""
        for name, (start, turn) in list(self.open_tools.items()):
            turn["tool_time"] = _r(turn["tool_time"] + (t - start))
        self.open_tools.clear()
        if self.utt is not None and not self._is_backchannel_utt():
            self._fire_turn(None)
        self.utt = None
        self.user_speaking = False
        self.overlap_start = None
        self.overlap_floor = None

    def on_end(self, t):
        self.end = _r(t)
        self._close(t)

    def finish(self):
        if self.end is None and self.last_t is not None:
            self._close(self.last_t)

    # ---- validation --------------------------------------------------
    def feed(self, ln, raw):
        if not isinstance(raw, str):
            if isinstance(raw, (bytes, bytearray)):
                try:
                    raw = raw.decode("utf-8")
                except UnicodeDecodeError:
                    self.err(ln, "bad_json")
                    return
            else:
                self.err(ln, "bad_json")
                return
        s = raw.strip()
        if not s or s.startswith("#"):
            return
        try:
            ev = json.loads(s)
        except (ValueError, RecursionError):
            self.err(ln, "bad_json")
            return
        if not isinstance(ev, dict):
            self.err(ln, "bad_json")
            return
        t = ev.get("t")
        if not _is_num(t) or t < 0:
            self.err(ln, "bad_t")
            return
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in EVENT_TYPES:
            self.err(ln, "bad_type")
            return
        if self.end is not None:
            self.err(ln, "after_end")
            return
        if self.last_t is not None and t < self.last_t:
            self.err(ln, "out_of_order")
            return
        # field checks
        if typ == "vad":
            if not isinstance(ev.get("speaking"), bool):
                self.err(ln, "bad_field")
                return
        elif typ == "stt":
            if not isinstance(ev.get("text"), str) or not isinstance(ev.get("final"), bool):
                self.err(ln, "bad_field")
                return
        elif typ == "agent_audio":
            if not isinstance(ev.get("playing"), bool):
                self.err(ln, "bad_field")
                return
        elif typ == "tool":
            name, phase = ev.get("name"), ev.get("phase")
            if not isinstance(name, str) or not name.strip() or not isinstance(phase, str):
                self.err(ln, "bad_field")
                return
            if phase not in ("start", "end"):
                self.err(ln, "bad_tool")
                return
        elif typ == "config":
            for k in SETTINGS:
                if k in ev and (not _is_num(ev[k]) or ev[k] < 0):
                    self.err(ln, "bad_config")
                    return

        self.last_t = t
        self.advance(t)
        if typ == "vad":
            self.on_vad(ev, t)
        elif typ == "stt":
            self.on_stt(ev, t)
        elif typ == "agent_audio":
            self.on_agent_audio(ev, t)
        elif typ == "tool":
            self.on_tool(ev, t, ln)
        elif typ == "config":
            self.on_config(ev, t, ln)
            self.advance(t)
        else:
            self.on_end(t)


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    """Replay an event log (list of JSON Lines strings). Never raises on bad input."""
    if isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", errors="replace")
        lines = lines.splitlines()
    if lines is None:
        lines = []
    settings = {}
    defaults = {"min_silence": 0.5, "slow_silence": 1.2, "max_wait": 3.0,
                "interrupt_min": 0.3}
    for k, v in (("min_silence", min_silence), ("slow_silence", slow_silence),
                 ("max_wait", max_wait), ("interrupt_min", interrupt_min)):
        settings[k] = float(v) if _is_num(v) and v >= 0 else defaults[k]
    r = _Replay(settings)
    try:
        it = list(lines)
    except TypeError:
        it = []
    for i, raw in enumerate(it, start=1):
        r.feed(i, raw)
    r.finish()
    return {"turns": r.turns, "interrupts": r.interrupts,
            "errors": r.errors, "end": r.end}


def _pct(sorted_vals, p):
    n = len(sorted_vals)
    k = max(1, math.ceil(p / 100.0 * n))
    return sorted_vals[k - 1]


def _fmt(x):
    return "%.3f" % x if _is_num(x) else "-"


def report(result):
    """Render a replay() result as a fixed-layout text report."""
    turns = result.get("turns", []) or []
    interrupts = result.get("interrupts", []) or []
    errors = result.get("errors", []) or []
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
           " #  reply_at  latency  tools  int  text"]
    for tr in turns:
        text = " ".join(str(tr.get("text") or "").splitlines())
        row = "%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n"), _fmt(tr.get("reply_at")), _fmt(tr.get("latency")),
            _fmt(tr.get("tool_time") or 0.0),
            "yes" if tr.get("interrupted") else "no", text)
        out.append(row.rstrip())
    lats = sorted(tr["latency"] for tr in turns if _is_num(tr.get("latency")))
    if lats:
        out.append("latency p50: %.3f  p90: %.3f  max: %.3f"
                   % (_pct(lats, 50), _pct(lats, 90), lats[-1]))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append("  line %d: %s" % (ln, code))
    return "\n".join(out)
