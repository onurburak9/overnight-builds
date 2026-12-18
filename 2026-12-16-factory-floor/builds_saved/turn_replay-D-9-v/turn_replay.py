"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

Decisions this module makes where the brief is silent (see report() / replay() docs):

Parsing (each non-blank, non-'#' line, numbered from 1 counting every line):
  bad_json      not JSON, or not a JSON object
  after_end     any event after the first `end` event (including a second `end`)
  bad_t         `t` missing, not a number (bools rejected), not finite, or negative
  bad_type      `type` missing or not one of the known types
  out_of_order  `t` earlier than the previous accepted event
  bad_field     a required field missing or of the wrong type
  bad_config    `config` with an unknown key or a non-positive / non-numeric value
                (the whole config event is then ignored)
  stray_tool    tool `end` with no running tool of that name
  bad_tool      tool `phase` not "start"/"end", or `start` of a tool already running
Rejected lines change no state.  Checks run in the order listed above.

Turns:
  * A user segment starts with vad speaking=true.  When vad goes false the silence
    timer starts at `user_end`.  The wait depends on the transcript at hand:
      - last final transcript ends in . ? !   -> min_silence
      - last final transcript does not        -> slow_silence
      - no final yet (only a partial, or nothing) -> max_wait
    (A partial arriving after a final does not change this: the last final decides.)
    Transcripts arriving during the silence re-evaluate the wait (still measured from
    user_end); the decision is never earlier than the transcript that enabled it.
    Speech resuming before the decision continues the same turn.
  * At the decision the turn gets its number (1, 2, ...) and `reply_at`.  A segment
    with no transcript text is noise and makes no turn.  A segment that overlapped
    agent audio and did not count as an interrupt is a backchannel and makes no turn.
  * `first_audio` is the first agent_audio playing=true at or after reply_at and
    before the user starts the next segment; latency = first_audio - user_end.
  * If the log has an `end` event, decisions due after it are never taken: such a turn
    is still listed with reply_at None.  Without an `end`, pending decisions are taken
    at their due time.
Interrupts:
  * User speech overlapping agent audio counts once per user segment, when the
    continuous overlap reaches interrupt_min (at = overlap start + interrupt_min) or
    when a transcript arrives for a segment that overlapped agent audio (the agent may
    have stopped by the time the transcript lands) whose words are not all backchannel
    words ("yeah", "ok", ...), whichever comes first.  `turn` is the most recent
    decided turn (the one whose reply was cut off), None before any turn; that turn
    gets interrupted=True.
Tools:
  * A tool run belongs to the most recent decided turn at its start (none before the
    first turn).  tool_time sums run durations; runs still open are closed at `end`
    (or at the last accepted event if there is no `end`).  `tools` lists names in
    start order.
Numbers in the result are rounded to 6 decimals.
"""

import json
import math
import re

_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
_SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
_BACKCHANNEL = {
    "yeah", "yea", "yes", "yep", "yup", "ok", "okay", "k", "uh", "huh", "uh-huh",
    "uhhuh", "mhm", "mm", "mmhm", "mm-hmm", "hmm", "hm", "right", "sure", "ah",
    "oh", "alright", "cool", "got", "it", "gotcha", "i", "see",
}


def _r(x):
    return None if x is None else round(x, 6)


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _is_real_text(text):
    words = re.findall(r"[a-z0-9'\-]+", text.lower())
    words = [w.strip("'-") for w in words]
    words = [w for w in words if w]
    if not words:
        return False
    return not all(w in _BACKCHANNEL for w in words)


class _Replay:
    def __init__(self, settings):
        self.s = dict(settings)
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None
        self.last_t = None
        # user state
        self.speaking = False
        self.seg = None            # active segment (speaking or awaiting decision)
        self.awaiting = None       # turn dict awaiting first agent audio
        # agent
        self.audio = False
        self.audio_start = None
        # tools
        self.open_tools = {}       # name -> (start, turn or None)
        self.last_turn = None

    # ---- segments -------------------------------------------------------
    def _new_seg(self):
        return {"finals": [], "partial": "", "newest": None, "user_end": None,
                "speech_start": None, "overlap": False, "overlap_start": None,
                "interrupted": False, "interrupt_at": None, "stt_seen_at": None,
                "last_final": None, "final_seen_at": None}

    def _seg_text(self, seg):
        parts = list(seg["finals"])
        if seg["partial"]:
            parts.append(seg["partial"])
        return " ".join(p for p in parts if p).strip()

    def _deadline(self, seg):
        if seg["user_end"] is None or self.speaking:
            return None
        last_final = seg["last_final"]
        if last_final is None:
            return seg["user_end"] + self.s["max_wait"]
        text = last_final.rstrip()
        wait = self.s["min_silence"] if text.endswith((".", "?", "!")) else self.s["slow_silence"]
        return max(seg["user_end"] + wait, seg["final_seen_at"])

    def _decide(self, seg, at):
        self.seg = None
        text = self._seg_text(seg)
        if not text:
            return
        if seg["overlap"] and not seg["interrupted"]:
            return  # backchannel over agent audio
        turn = {"n": len(self.turns) + 1, "text": text, "reply_at": _r(at),
                "user_end": _r(seg["user_end"]), "first_audio": None, "latency": None,
                "tools": [], "tool_time": 0.0, "interrupted": False}
        self.turns.append(turn)
        if at is not None:
            self.last_turn = turn
            self.awaiting = turn

    # ---- interrupts -----------------------------------------------------
    def _flag_interrupt(self, seg, at):
        if seg["interrupted"]:
            return
        seg["interrupted"] = True
        seg["interrupt_at"] = at
        n = None
        if self.last_turn is not None:
            n = self.last_turn["n"]
            self.last_turn["interrupted"] = True
        self.interrupts.append({"at": _r(at), "turn": n})

    def _overlap_check(self, t):
        seg = self.seg
        if seg is None or seg["interrupted"] or seg["overlap_start"] is None:
            return
        if not (self.speaking and self.audio):
            return
        if t - seg["overlap_start"] >= self.s["interrupt_min"] - 1e-9:
            self._flag_interrupt(seg, seg["overlap_start"] + self.s["interrupt_min"])

    def _start_overlap(self, t):
        seg = self.seg
        if seg is not None and self.speaking and self.audio:
            seg["overlap"] = True
            if seg["overlap_start"] is None:
                seg["overlap_start"] = t

    def _end_overlap(self, t):
        self._overlap_check(t)
        if self.seg is not None:
            self.seg["overlap_start"] = None

    # ---- time -----------------------------------------------------------
    def advance(self, t, inclusive=True):
        """Fire everything due up to time t."""
        self._overlap_check(t)
        seg = self.seg
        if seg is not None:
            d = self._deadline(seg)
            if d is not None and (d <= t + 1e-9 if inclusive else d < t):
                self._decide(seg, d)

    # ---- events ---------------------------------------------------------
    def on_vad(self, t, speaking):
        if speaking:
            if self.speaking:
                return
            self.speaking = True
            self.awaiting = None
            if self.seg is None:
                self.seg = self._new_seg()
                self.seg["speech_start"] = t
            self.seg["user_end"] = None
            self._start_overlap(t)
        else:
            if not self.speaking:
                return
            self._end_overlap(t)
            self.speaking = False
            if self.seg is not None:
                self.seg["user_end"] = t

    def on_stt(self, t, text, final):
        seg = self.seg
        if seg is None:
            return  # transcript outside any user segment: ignored
        if final:
            if text.strip():
                seg["finals"].append(text.strip())
            seg["partial"] = ""
            seg["newest"] = ("final", text)
            seg["last_final"] = text
            seg["final_seen_at"] = t
        else:
            seg["partial"] = text.strip()
            seg["newest"] = ("partial", text)
        seg["stt_seen_at"] = t
        if seg["overlap"] and not seg["interrupted"] and _is_real_text(text):
            self._flag_interrupt(seg, t)

    def on_audio(self, t, playing):
        if playing:
            if self.audio:
                return
            self.audio = True
            self.audio_start = t
            if self.awaiting is not None:
                turn = self.awaiting
                turn["first_audio"] = _r(t)
                turn["latency"] = _r(t - turn["user_end"])
                self.awaiting = None
            self._start_overlap(t)
        else:
            if not self.audio:
                return
            self._end_overlap(t)
            self.audio = False

    def close_tool(self, name, t):
        start, turn = self.open_tools.pop(name)
        if turn is not None:
            turn["tool_time"] = _r(turn["tool_time"] + max(0.0, t - start))

    def finish(self, end_t):
        if end_t is not None:
            self.advance(end_t)
            if self.seg is not None:
                self._overlap_check(end_t)
                self._decide(self.seg, None)
            close_at = end_t
        else:
            # no end: keep firing pending decisions at their own time
            if self.seg is not None and not self.speaking:
                d = self._deadline(self.seg)
                self._decide(self.seg, d)
            elif self.seg is not None:
                if self.last_t is not None:
                    self._overlap_check(self.last_t)
                self._decide(self.seg, None)
            close_at = self.last_t
        for name in list(self.open_tools):
            self.close_tool(name, close_at if close_at is not None else self.open_tools[name][0])


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict:
    st = _Replay({"min_silence": min_silence, "slow_silence": slow_silence,
                  "max_wait": max_wait, "interrupt_min": interrupt_min})
    if lines is None:
        lines = []
    elif isinstance(lines, str):
        lines = lines.splitlines()
    for idx, raw in enumerate(lines, 1):
        try:
            _one(st, idx, raw)
        except Exception:  # never crash on a line
            st.errors.append((idx, "bad_field"))
    try:
        st.finish(st.end)
    except Exception:
        pass
    return {"turns": st.turns, "interrupts": st.interrupts,
            "errors": st.errors, "end": _r(st.end)}


def _one(st, idx, raw):
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    if not isinstance(raw, str):
        st.errors.append((idx, "bad_json"))
        return
    s = raw.strip()
    if not s or s.startswith("#"):
        return
    try:
        ev = json.loads(s)
    except Exception:
        st.errors.append((idx, "bad_json"))
        return
    if not isinstance(ev, dict):
        st.errors.append((idx, "bad_json"))
        return
    if st.end is not None:
        st.errors.append((idx, "after_end"))
        return
    t = ev.get("t")
    if not _is_num(t) or t < 0:
        st.errors.append((idx, "bad_t"))
        return
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in _TYPES:
        st.errors.append((idx, "bad_type"))
        return
    if st.last_t is not None and t < st.last_t:
        st.errors.append((idx, "out_of_order"))
        return

    # validate fields before touching state
    if typ == "vad":
        if not isinstance(ev.get("speaking"), bool):
            st.errors.append((idx, "bad_field"))
            return
    elif typ == "stt":
        if not isinstance(ev.get("text"), str) or not isinstance(ev.get("final"), bool):
            st.errors.append((idx, "bad_field"))
            return
    elif typ == "agent_audio":
        if not isinstance(ev.get("playing"), bool):
            st.errors.append((idx, "bad_field"))
            return
    elif typ == "tool":
        name, phase = ev.get("name"), ev.get("phase")
        if not isinstance(name, str) or not name or not isinstance(phase, str):
            st.errors.append((idx, "bad_field"))
            return
        if phase not in ("start", "end"):
            st.errors.append((idx, "bad_tool"))
            return
        if phase == "start" and name in st.open_tools:
            st.errors.append((idx, "bad_tool"))
            return
        if phase == "end" and name not in st.open_tools:
            st.errors.append((idx, "stray_tool"))
            return
    elif typ == "config":
        new = {}
        for k, v in ev.items():
            if k in ("t", "type"):
                continue
            if k not in _SETTINGS or not _is_num(v) or v <= 0:
                st.errors.append((idx, "bad_config"))
                return
            new[k] = float(v)

    # accepted: move time forward, then apply
    st.advance(t)
    st.last_t = t
    if typ == "vad":
        st.on_vad(t, ev["speaking"])
    elif typ == "stt":
        st.on_stt(t, ev["text"], ev["final"])
        st.advance(t)  # a transcript may make a decision due right now
    elif typ == "agent_audio":
        st.on_audio(t, ev["playing"])
    elif typ == "tool":
        if ev["phase"] == "start":
            st.open_tools[ev["name"]] = (t, st.last_turn)
            if st.last_turn is not None:
                st.last_turn["tools"].append(ev["name"])
        else:
            st.close_tool(ev["name"], t)
    elif typ == "config":
        st.s.update(new)
    elif typ == "end":
        st.end = t


def _fmt(x):
    return "-" if x is None else "%.3f" % x


def _pct(vals, p):
    if not vals:
        return None
    k = max(1, math.ceil(p * len(vals)))
    return sorted(vals)[k - 1]


def report(result: dict) -> str:
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
           "%2s  %8s  %7s  %5s  %-3s  %s" % ("#", "reply_at", "latency", "tools", "int", "text")]
    lats = []
    for tr in turns:
        lat = tr.get("latency")
        if lat is not None:
            lats.append(lat)
        out.append("%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n"), _fmt(tr.get("reply_at")), _fmt(lat),
            _fmt(tr.get("tool_time") or 0.0),
            "yes" if tr.get("interrupted") else "no", tr.get("text", "")))
    out.append("latency p50: %s  p90: %s  max: %s" % (
        _fmt(_pct(lats, 0.5)), _fmt(_pct(lats, 0.9)), _fmt(max(lats) if lats else None)))
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
