"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

Standard library only.  See SPEC.md for the brief; the decisions taken where
the brief is silent are documented inline (look for "Decision:").
"""

import json
import math

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
EVENT_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")

# Decision: words that on their own are a backchannel, not a real interruption.
BACKCHANNEL = frozenset(
    "yeah yes yep yup ok okay k uh huh uh-huh mhm mm mmm hmm hm right sure "
    "alright got it oh ah".split()
)


def _is_num(v):
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v))


def _r(x):
    return None if x is None else round(x, 6)


def _is_real_speech(text):
    words = []
    for w in text.lower().split():
        w = w.strip(".,!?;:'\"()-")
        if w:
            words.append(w)
    return any(w not in BACKCHANNEL for w in words)


def _validate(ev):
    """Return an error code for a structurally invalid event, else None."""
    typ = ev.get("type")
    if typ == "vad":
        if not isinstance(ev.get("speaking"), bool):
            return "bad_field"
    elif typ == "stt":
        if not isinstance(ev.get("text"), str) or not isinstance(ev.get("final"), bool):
            return "bad_field"
    elif typ == "agent_audio":
        if not isinstance(ev.get("playing"), bool):
            return "bad_field"
    elif typ == "tool":
        name = ev.get("name")
        if not isinstance(name, str) or not name.strip() or ev.get("phase") not in ("start", "end"):
            return "bad_tool"
    elif typ == "config":
        for k, v in ev.items():
            if k in ("t", "type"):
                continue
            if k not in SETTINGS or not _is_num(v) or v <= 0:
                return "bad_config"
    return None


class _Segment:
    """A user turn in progress (not yet replied to)."""

    def __init__(self):
        self.finals = []
        self.partial = None
        self.speaking = True
        self.user_end = None
        self.floor = None          # reply can't be decided before this time
        self.overlapped = False    # user spoke over agent audio
        self.interrupted = False   # this segment already produced an interrupt
        self.backchannel = False   # overlapped, short, agent kept talking
        self.audio_at = None       # agent audio started after user_end, before commit

    def text(self):
        parts = [f.strip() for f in self.finals if f.strip()]
        if parts:
            return " ".join(parts)
        return (self.partial or "").strip()


class _Replay:
    def __init__(self, settings):
        self.s = dict(settings)
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None
        self.cur = None
        self.playing = False
        self.overlap_start = None
        self.open_tools = {}
        self.last_t = None
        self.last_seg = None       # (segment, turn) of the last committed turn

    # -- timers ---------------------------------------------------------
    def _reply_time(self):
        c = self.cur
        if c is None or c.speaking or c.user_end is None:
            return None
        if c.finals:
            # Decision: closing quotes/brackets after the mark don't hide it ("Really?").
            last = c.finals[-1].strip().rstrip("\"')]}\u201d\u2019\u00bb ")
            wait = self.s["min_silence"] if last[-1:] in (".", "?", "!") else self.s["slow_silence"]
        else:
            wait = self.s["max_wait"]
        return max(c.user_end + wait, c.floor)

    def _interrupt_time(self):
        c = self.cur
        if (self.overlap_start is None or c is None or c.interrupted
                or not c.speaking or not self.playing):
            return None
        return self.overlap_start + self.s["interrupt_min"]

    def advance(self, t, final=False):
        """Fire every timer due at or before t (all of them if final)."""
        while True:
            r = self._reply_time()
            i = self._interrupt_time()
            cands = [(x, k) for x, k in ((i, "int"), (r, "reply")) if x is not None
                     and (final and k == "reply" or (t is not None and x <= t))]
            if not cands:
                return
            when, kind = min(cands)
            if kind == "int":
                self._interrupt(when)
            else:
                self._commit(when)

    def _interrupt(self, at):
        c = self.cur
        c.interrupted = True
        c.backchannel = False
        if self.turns:
            turn = self.turns[-1]
            turn["interrupted"] = True
            self.interrupts.append({"at": _r(at), "turn": turn["n"]})
        else:
            # Decision: barge-in over agent audio before any turn (e.g. a
            # greeting) still counts; there is no turn to blame, so turn None.
            self.interrupts.append({"at": _r(at), "turn": None})

    def _new_turn(self, c, reply_at):
        turn = {
            "n": len(self.turns) + 1,
            "text": c.text(),
            "reply_at": _r(reply_at),
            "user_end": _r(c.user_end),
            "first_audio": None,
            "latency": None,
            "tools": [],
            "tool_time": 0.0,
            "interrupted": False,
        }
        if c.audio_at is not None and c.user_end is not None:
            # Agent audio started after the user stopped but before the
            # modelled reply time: that is still what the user heard.
            turn["first_audio"] = _r(c.audio_at)
            turn["latency"] = _r(c.audio_at - c.user_end)
        self.turns.append(turn)
        return turn

    def _commit(self, reply_at):
        c = self.cur
        self.cur = None
        if c.backchannel:
            self.last_seg = None
            return  # Decision: a backchannel over agent audio is not a turn.
        self.last_seg = (c, self._new_turn(c, reply_at))

    # -- events -----------------------------------------------------------
    def event(self, ev):
        t = ev["t"]
        typ = ev["type"]
        self.advance(t)
        self.last_t = t
        c = self.cur
        if typ == "vad":
            if ev["speaking"]:
                if c is None:
                    c = self.cur = _Segment()
                elif not c.speaking:
                    c.speaking = True
                    c.user_end = None
                    c.backchannel = False
                    c.audio_at = None
                else:
                    return
                if self.playing:
                    self.overlap_start = t
                    c.overlapped = True
            else:
                if c is not None and c.speaking:
                    c.speaking = False
                    c.user_end = t
                    c.floor = t
                    self.overlap_start = None
                    if c.overlapped and not c.interrupted and self.playing:
                        c.backchannel = True
        elif typ == "stt":
            if c is None:
                # Decision: a late final for the turn just committed (STT lags
                # VAD) is added to that turn's text; reply_at is unchanged.
                # A partial, or STT with no VAD-detected speech at all, is
                # ignored: turns are defined by VAD.
                if ev["final"] and self.last_seg is not None:
                    seg, turn = self.last_seg
                    seg.finals.append(ev["text"])
                    seg.partial = None
                    turn["text"] = seg.text()
                return
            if ev["final"]:
                c.finals.append(ev["text"])
                c.partial = None
                if (c.overlapped and not c.interrupted
                        and _is_real_speech(ev["text"])):
                    self._interrupt(t)
            else:
                c.partial = ev["text"]
            if not c.speaking:
                c.floor = t
        elif typ == "agent_audio":
            if ev["playing"]:
                if self.playing:
                    return
                self.playing = True
                if (c is not None and not c.speaking and c.user_end is not None
                        and not c.backchannel):
                    if c.audio_at is None:
                        c.audio_at = t
                elif self.turns and self.turns[-1]["first_audio"] is None:
                    turn = self.turns[-1]
                    turn["first_audio"] = _r(t)
                    if turn["user_end"] is not None:
                        turn["latency"] = _r(t - turn["user_end"])
                if c is not None and c.speaking:
                    self.overlap_start = t
                    c.overlapped = True
            else:
                self.playing = False
                self.overlap_start = None
        elif typ == "config":
            for k in SETTINGS:
                if k in ev:
                    self.s[k] = ev[k]
            if c is not None and not c.speaking and c.user_end is not None:
                c.floor = t
        elif typ == "end":
            self.end = t
            self._close_tools(t)

    def tool(self, ev):
        """Return an error code or None."""
        t, name = ev["t"], ev["name"]
        self.advance(t)
        self.last_t = t
        if ev["phase"] == "start":
            if not self.turns:
                return "stray_tool"
            if name in self.open_tools:
                return "bad_tool"
            turn = self.turns[-1]
            self.open_tools[name] = (t, turn)
            turn["tools"].append(name)
        else:
            if name not in self.open_tools:
                return "stray_tool"
            start, turn = self.open_tools.pop(name)
            turn["tool_time"] = _r(turn["tool_time"] + (t - start))
        return None

    def _close_tools(self, t):
        for name, (start, turn) in list(self.open_tools.items()):
            turn["tool_time"] = _r(turn["tool_time"] + (t - start))
        self.open_tools.clear()

    def finish(self):
        if self.end is None:
            # No end marker: nothing contradicts a pending reply, so it fires.
            self.advance(None, final=True)
            if self.last_t is not None:
                self._close_tools(self.last_t)
        c = self.cur
        if c is not None and not c.backchannel and (c.speaking or c.user_end is not None):
            self._new_turn(c, None)  # unfinished turn: never replied to
        self.cur = None


def _iter_lines(lines):
    if isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    try:
        return list(lines)
    except Exception:
        return []


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict:
    # Decision: bad settings are a caller error, not a log error; fail loudly
    # up front instead of blaming valid log lines later.  Same rule as config.
    for name, v in (("min_silence", min_silence), ("slow_silence", slow_silence),
                    ("max_wait", max_wait), ("interrupt_min", interrupt_min)):
        if not _is_num(v) or v <= 0:
            raise ValueError("%s must be a finite number > 0, got %r" % (name, v))
    st = _Replay({"min_silence": min_silence, "slow_silence": slow_silence,
                  "max_wait": max_wait, "interrupt_min": interrupt_min})
    last_t = None
    ended = False
    for no, raw in enumerate(_iter_lines(lines), start=1):
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", "replace")
            if not isinstance(raw, str):
                st.errors.append((no, "bad_json"))
                continue
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            try:
                ev = json.loads(s)
            except (ValueError, RecursionError):
                st.errors.append((no, "bad_json"))
                continue
            if not isinstance(ev, dict):
                st.errors.append((no, "bad_json"))
                continue
            t = ev.get("t")
            if not _is_num(t) or t < 0:
                st.errors.append((no, "bad_t"))
                continue
            if ev.get("type") not in EVENT_TYPES or not isinstance(ev.get("type"), str):
                st.errors.append((no, "bad_type"))
                continue
            code = _validate(ev)
            if code:
                st.errors.append((no, code))
                continue
            if ended:
                st.errors.append((no, "after_end"))
                continue
            if last_t is not None and t < last_t:
                st.errors.append((no, "out_of_order"))
                continue
            last_t = t
            if ev["type"] == "tool":
                code = st.tool(ev)
                if code:
                    st.errors.append((no, code))
                continue
            st.event(ev)
            if ev["type"] == "end":
                ended = True
        except Exception:  # last-resort guard: never crash on a messy log
            st.errors.append((no, "bad_field"))
    try:
        st.finish()
    except Exception:
        pass
    return {"turns": st.turns, "interrupts": st.interrupts,
            "errors": st.errors, "end": st.end}


def _fmt(v):
    if v is None:
        return "-"
    if _is_num(v):
        return "%.3f" % v
    return str(v)


def _pct(sorted_vals, p):
    if not sorted_vals:
        return None
    k = max(0, math.ceil(p * len(sorted_vals)) - 1)  # nearest rank
    return sorted_vals[k]


def _one_line(v):
    return " ".join(str(v).splitlines())


def report(result: dict) -> str:
    if not isinstance(result, dict):
        result = {}

    def _list(key):
        v = result.get(key)
        return v if isinstance(v, (list, tuple)) else []

    turns = [t for t in _list("turns") if isinstance(t, dict)]
    interrupts = _list("interrupts")
    errors = _list("errors")
    out = [
        "TURN REPORT",
        "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
        " #  reply_at  latency  tools  int  text",
    ]
    for t in turns:
        n = t.get("n")
        row = "%2s  %8s  %7s  %5s  %-3s  %s" % (
            "" if n is None else _one_line(n), _fmt(t.get("reply_at")),
            _fmt(t.get("latency")), _fmt(t.get("tool_time") or 0.0),
            "yes" if t.get("interrupted") else "no", _one_line(t.get("text") or ""))
        out.append(row.rstrip())
    lats = sorted(t["latency"] for t in turns if _is_num(t.get("latency")))
    out.append("latency p50: %s  p90: %s  max: %s" % (
        _fmt(_pct(lats, 0.5)), _fmt(_pct(lats, 0.9)), _fmt(lats[-1] if lats else None)))
    if errors:
        out.append("errors:")
        for e in errors:
            if isinstance(e, (list, tuple)) and len(e) == 2:
                out.append("  line %s: %s" % (_one_line(e[0]), _one_line(e[1])))
            else:
                out.append("  %s" % _one_line(e))
    return "\n".join(out)
