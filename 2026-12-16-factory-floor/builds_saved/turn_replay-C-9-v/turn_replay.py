"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

Decisions this module makes where the brief is silent (see report() / replay() docs):

Parsing (each non-blank, non-'#' line, numbered from 1 counting every line):
  bad_json      not JSON, or not a JSON object (checked before after_end)
  after_end     any event after the first `end` event (including a second `end`)
  bad_t         `t` missing, not a number (bools rejected), not finite, or negative
  bad_type      `type` missing or not one of the known types
  out_of_order  `t` earlier than the previous accepted event
  bad_field     a required field missing or of the wrong type (tool: `name`)
  bad_config    `config` with an unknown key or a negative / non-numeric value
                (the whole config event is then ignored; 0 is allowed)
  stray_tool    tool `end` with no running tool of that name
  bad_tool      tool `phase` not "start"/"end" (any type), or `start` of a running tool
Rejected lines change no state.  Checks run in the order listed above.
replay() raises ValueError for invalid keyword settings (caller error, not log data).

Turns:
  * A user segment starts with vad speaking=true.  When vad goes false the silence
    timer starts at `user_end`.  The wait depends on the transcripts at hand:
      - last final ends in . ? ! (ignoring closing quotes/brackets; "..." does not
        count)                                         -> min_silence
      - last final does not                             -> slow_silence
      - no final yet (only a partial, or nothing)       -> max_wait
    The decision is never earlier than the final that enabled it, nor earlier than a
    `config` event that changed the settings (settings are never retroactive).
    Speech resuming before (or exactly at) the decision continues the same turn.
  * Turn text is the finals joined by spaces (a final that extends the previous one,
    i.e. a cumulative final, replaces it); with no final, the latest partial.
  * A final arriving after its turn was decided, before the user speaks again, is
    added to that turn's text (or replaces it if the turn only had a partial).
  * Logs with no vad events: each transcript opens/extends a segment and its time is
    taken as user_end.
  * At the decision the turn gets its number (1, 2, ...) and `reply_at`.  A segment
    with no transcript text is noise and makes no turn.  A segment that overlapped
    agent audio, did not count as an interrupt and whose words are all backchannel
    ("yeah", "ok", "mhm", ...) is a backchannel and makes no turn.
  * `first_audio` is the agent_audio playing=true that starts after user_end: either
    one already started during the silence, or the first at/after reply_at before the
    user speaks again; latency = first_audio - user_end.
  * If the log has an `end` event, decisions due after it are never taken: such a turn
    is still listed with reply_at None.  Without an `end`, pending decisions are taken
    at their due time.
Interrupts:
  * Counted once per user segment that overlaps agent audio, when the continuous
    overlap reaches interrupt_min (at = overlap start + interrupt_min) or when the
    segment has real (non-backchannel, any script) words and has overlapped agent
    audio (at = the later of the transcript and the overlap start), whichever first.
    `turn` is the most recent decided turn (the one whose reply was cut off), None
    before any turn; that turn gets interrupted=True.
Tools:
  * A tool run belongs to the most recent decided turn at its start (none before the
    first turn).  tool_time is the wall time covered by the turn's runs (overlapping
    runs counted once); runs still open are closed at `end` (or at the last accepted
    event if there is no `end`).  `tools` lists names in start order.
Numbers in the result are rounded to 6 decimals.
"""

import json
import math
import re

_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
_SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
# Acknowledgement / filler tokens only.  Words that also carry meaning on their own
# ("yes", "right", "sure", "i", "see", "it", ...) are deliberately not listed.
_BACKCHANNEL = {
    "yeah", "yea", "yep", "yup", "ok", "okay", "k", "uh", "um", "umm", "uhm", "huh",
    "uh-huh", "uhhuh", "mhm", "mm", "mmm", "mmhm", "mm-hmm", "hmm", "hm", "ah", "oh",
}
_CLOSERS = "\"'”’»)]}》」』）"
_FINISHED = (".", "?", "!", "。", "？", "！")


def _r(x):
    return None if x is None else round(x, 6)


def _is_num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except (OverflowError, ValueError):
        return False


def _words(text):
    words = re.findall(r"[\w'\-]+", text.lower())
    words = [w.strip("'-_") for w in words]
    return [w for w in words if w]


def _is_real_text(text):
    words = _words(text)
    if not words:
        return False
    return not all(w in _BACKCHANNEL for w in words)


def _looks_finished(text):
    text = text.rstrip().rstrip(_CLOSERS).rstrip()
    if text.endswith(("...", "…")):
        return False
    return text.endswith(_FINISHED)


def _union_len(ivs):
    total, cur_s, cur_e = 0.0, None, None
    for a, b in sorted(ivs):
        if cur_e is None or a > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = a, b
        else:
            cur_e = max(cur_e, b)
    if cur_e is not None:
        total += cur_e - cur_s
    return total


class _Replay:
    def __init__(self, settings):
        self.s = dict(settings)
        self.config_at = None      # time of the last accepted config change
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None
        self.last_t = None
        # user state
        self.vad_seen = False
        self.speaking = False
        self.seg = None            # active segment (speaking or awaiting decision)
        self.awaiting = None       # turn dict awaiting first agent audio
        self.late = None           # [turn, text_from_partial_only]: target for late finals
        # agent
        self.audio = False
        self.audio_start = None
        # tools
        self.open_tools = {}       # name -> (start, turn or None)
        self.tool_iv = {}          # turn n -> [(start, end), ...]
        self.last_turn = None

    # ---- segments -------------------------------------------------------
    def _new_seg(self, t):
        return {"finals": [], "partial": "", "last_final": None, "final_at": None,
                "user_end": None, "speech_start": t, "overlap": False,
                "overlap_start": None, "interrupted": False}

    def _seg_text(self, seg):
        if seg["finals"]:
            return " ".join(seg["finals"]).strip()
        return seg["partial"].strip()

    def _deadline(self, seg):
        if seg["user_end"] is None or self.speaking:
            return None
        if seg["last_final"] is not None:
            fin = _looks_finished(seg["last_final"])
            wait = self.s["min_silence"] if fin else self.s["slow_silence"]
        else:
            wait = self.s["max_wait"]
        d = seg["user_end"] + wait
        if seg["last_final"] is not None and seg["final_at"] is not None:
            d = max(d, seg["final_at"])
        if self.config_at is not None:
            d = max(d, self.config_at)
        return d

    def _decide(self, seg, at):
        self.seg = None
        text = self._seg_text(seg)
        if not text:
            return
        if seg["overlap"] and not seg["interrupted"] and not _is_real_text(text):
            return  # backchannel over agent audio
        turn = {"n": len(self.turns) + 1, "text": text, "reply_at": _r(at),
                "user_end": _r(seg["user_end"]), "first_audio": None, "latency": None,
                "tools": [], "tool_time": 0.0, "interrupted": False}
        self.turns.append(turn)
        if at is not None:
            self.last_turn = turn
            self.late = [turn, not seg["finals"]]
            if (self.audio and self.audio_start is not None and seg["user_end"] is not None
                    and self.audio_start >= seg["user_end"]):
                # agent audio started during the silence: that is the reply the user hears
                turn["first_audio"] = _r(self.audio_start)
                turn["latency"] = _r(self.audio_start - seg["user_end"])
            else:
                self.awaiting = turn

    # ---- interrupts -----------------------------------------------------
    def _flag_interrupt(self, seg, at):
        if seg["interrupted"]:
            return
        seg["interrupted"] = True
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
            if not seg["interrupted"] and _is_real_text(self._seg_text(seg)):
                self._flag_interrupt(seg, t)  # real words already said, now over agent audio
            self._overlap_check(t)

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
            if d is not None and (d <= t + 1e-9 if inclusive else d < t - 1e-9):
                self._decide(seg, d)

    # ---- events ---------------------------------------------------------
    def on_vad(self, t, speaking):
        self.vad_seen = True
        if speaking:
            if self.speaking:
                return
            self.speaking = True
            self.awaiting = None
            if self.seg is None:
                self.seg = self._new_seg(t)
                self.late = None
            self.seg["user_end"] = None
            self._start_overlap(t)
        else:
            if not self.speaking:
                return
            self._end_overlap(t)
            self.speaking = False
            if self.seg is not None:
                self.seg["user_end"] = t

    @staticmethod
    def _add_final(finals, text):
        if finals:
            prev = finals[-1]
            if text.lower().startswith(prev.lower()):
                finals[-1] = text  # cumulative final: replaces the previous one
                return
            if prev.lower().startswith(text.lower()):
                return             # repeat of (part of) what we already have
        finals.append(text)

    def on_stt(self, t, text, final):
        stripped = text.strip()
        seg = self.seg
        if seg is None:
            if self.vad_seen:
                # late transcript for the turn just decided (no new speech since)
                if self.late is not None and final and stripped:
                    turn, partial_only = self.late
                    if partial_only:
                        turn["text"] = stripped
                        self.late[1] = False
                    else:
                        parts = [turn["text"]]
                        self._add_final(parts, stripped)
                        turn["text"] = " ".join(parts)
                return
            if not stripped:
                return
            # log without VAD: a transcript opens a segment
            self.seg = seg = self._new_seg(t)
            self.late = None
            self.awaiting = None
        if not self.vad_seen:
            seg["user_end"] = t
            if self.audio:
                seg["overlap"] = True
        if final:
            if stripped:
                self._add_final(seg["finals"], stripped)
                seg["last_final"] = stripped
                seg["final_at"] = t
            seg["partial"] = ""
        else:
            seg["partial"] = stripped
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
            ivs = self.tool_iv.setdefault(turn["n"], [])
            ivs.append((start, max(start, t)))
            turn["tool_time"] = _r(_union_len(ivs))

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
    settings = {"min_silence": min_silence, "slow_silence": slow_silence,
                "max_wait": max_wait, "interrupt_min": interrupt_min}
    for k, v in settings.items():
        if not _is_num(v) or v < 0:
            raise ValueError("replay(): %s must be a finite number >= 0, got %r" % (k, v))
    st = _Replay({k: float(v) for k, v in settings.items()})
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
        if not isinstance(name, str) or not name:
            st.errors.append((idx, "bad_field"))
            return
        if not isinstance(phase, str) or phase not in ("start", "end"):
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
            if k not in _SETTINGS or not _is_num(v) or v < 0:
                st.errors.append((idx, "bad_config"))
                return
            new[k] = float(v)

    # accepted: move time forward, then apply.  Speech resuming exactly at a decision's
    # due time continues the turn (the decision is not taken first).
    st.advance(t, inclusive=not (typ == "vad" and ev["speaking"]))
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
        if new:
            st.s.update(new)
            st.config_at = t  # new settings apply from now on, never retroactively
    elif typ == "end":
        st.end = t


def _fmt(x):
    return "-" if x is None else "%.3f" % x


def _pct(vals, p):
    if not vals:
        return None
    k = max(1, math.ceil(p * len(vals)))
    return sorted(vals)[k - 1]


def _num_or_none(x):
    return x if _is_num(x) else None


def report(result: dict) -> str:
    if not isinstance(result, dict):
        result = {}
    turns = [tr for tr in (result.get("turns") or []) if isinstance(tr, dict)]
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
           "%2s  %8s  %7s  %5s  %-3s  %s" % ("#", "reply_at", "latency", "tools", "int", "text")]
    lats = []
    for tr in turns:
        lat = _num_or_none(tr.get("latency"))
        if lat is not None:
            lats.append(lat)
        out.append("%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n"), _fmt(_num_or_none(tr.get("reply_at"))), _fmt(lat),
            _fmt(_num_or_none(tr.get("tool_time")) or 0.0),
            "yes" if tr.get("interrupted") else "no",
            " ".join(str(tr.get("text") or "").split())))
    out.append("latency p50: %s  p90: %s  max: %s" % (
        _fmt(_pct(lats, 0.5)), _fmt(_pct(lats, 0.9)), _fmt(max(lats) if lats else None)))
    if errors:
        out.append("errors:")
        for e in errors:
            if isinstance(e, (tuple, list)) and len(e) == 2:
                out.append("  line %s: %s" % (e[0], e[1]))
            else:
                out.append("  %s" % (e,))
    return "\n".join(out)
