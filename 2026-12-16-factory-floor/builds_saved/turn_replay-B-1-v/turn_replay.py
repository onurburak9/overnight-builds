"""turn_replay: replay a voice-agent event log (JSON Lines) into per-turn timing.

Clause ids (C1..C24) and decisions (A1..A32) refer to PLAN.md.
Standard library only (C1).
"""
import json
import math

__all__ = ["replay", "report"]

EPS = 1e-9
SETTING_KEYS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
EVENT_TYPES = {"vad", "stt", "agent_audio", "tool", "config", "end"}
BACKCHANNEL = {"yeah", "yep", "yes", "ok", "okay", "mhm", "mm hmm", "uh huh", "right", "sure"}
FINISH_MARKS = (".", "?", "!")


# ---------------------------------------------------------------- helpers
def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _finite(x):
    """isfinite that never raises (huge ints overflow float conversion)."""
    try:
        return math.isfinite(x)
    except (OverflowError, TypeError, ValueError):
        return False


def _valid_setting(v):
    return _is_num(v) and _finite(v) and v > 0


def _normalise(text):
    s = text.lower().replace("-", " ")
    s = "".join(ch for ch in s if ch.isalnum() or ch == " " or ch == "'")
    return " ".join(s.split())


_BC_PHRASES = sorted((p.split() for p in BACKCHANNEL), key=len, reverse=True)


def _is_real_speech(text):
    """Real speech unless the whole final is made only of backchannel phrases
    (e.g. "yeah", "yeah, ok", "uh-huh yeah")."""
    words = _normalise(text).split()
    if not words:
        return False
    i = 0
    while i < len(words):
        for ph in _BC_PHRASES:
            if words[i:i + len(ph)] == ph:
                i += len(ph)
                break
        else:
            return True
    return False


def _r(x):
    return None if x is None else round(float(x), 6)


class _Barge:
    __slots__ = ("onset", "target", "done")

    def __init__(self, onset, target):
        self.onset = onset
        self.target = target
        self.done = False


class _Turn:
    def __init__(self, n):
        self.n = n
        self.finals = []
        self.partial = None
        self.last_stt_final = False
        self.final_known_at = None
        self.silence_start = None
        self.user_end = None
        self.reply_at = None
        self.first_audio = None
        self.tools = []
        self.tool_time = 0.0
        self.interrupted = False
        self.barge = None

    def final_text(self):
        return " ".join(self.finals)

    def text(self):
        out = self.final_text()
        if not self.last_stt_final and self.partial:
            out = (out + " " + self.partial) if out else self.partial
        return out

    def to_dict(self):
        latency = None
        if self.first_audio is not None and self.user_end is not None:
            latency = self.first_audio - self.user_end
        return {
            "n": self.n,
            "text": self.text(),
            "reply_at": _r(self.reply_at),
            "user_end": _r(self.user_end),
            "first_audio": _r(self.first_audio),
            "latency": _r(latency),
            "tools": list(self.tools),
            "tool_time": round(float(self.tool_time), 6),
            "interrupted": bool(self.interrupted),
        }


# ---------------------------------------------------------------- state machine
class _Machine:
    def __init__(self, settings):
        self.settings = dict(settings)
        self.user_speaking = False
        self.agent_playing = False
        self.playing_target = None
        self.open_turn = None
        self.turns = []
        self.open_tools = {}  # name -> (start_t, turn, line_no)
        self.interrupts = []

    # -- timers (2.3)
    def _reply_deadline(self):
        turn = self.open_turn
        if turn is None or self.user_speaking or turn.silence_start is None:
            return None
        s = self.settings
        ftext = turn.final_text()
        if ftext and turn.last_stt_final:
            thr = s["min_silence"] if ftext.rstrip().endswith(FINISH_MARKS) else s["slow_silence"]
            deadline = turn.silence_start + thr
            if turn.final_known_at is not None:
                deadline = max(deadline, turn.final_known_at)
            return deadline
        return turn.silence_start + s["max_wait"]

    def _interrupt_deadline(self):
        turn = self.open_turn
        if turn is None or turn.barge is None or turn.barge.done:
            return None
        if not (self.user_speaking and self.agent_playing):
            return None
        return turn.barge.onset + self.settings["interrupt_min"]

    def fire_due(self, t, at_deadline=True):
        """Fire timers whose deadline <= t. Fire at the deadline, or at t if not at_deadline."""
        while True:
            dr = self._reply_deadline()
            di = self._interrupt_deadline()
            cands = []
            if dr is not None and dr <= t + EPS:
                cands.append((dr, 0))
            if di is not None and di <= t + EPS:
                cands.append((di, 1))
            if not cands:
                return
            cands.sort()
            deadline, kind = cands[0]
            when = deadline if at_deadline else t
            if at_deadline and abs(deadline - t) <= EPS:
                when = t
            if kind == 0:
                self._fire_reply(when)
            else:
                self._record_interrupt(self.open_turn.barge, when)

    def _fire_reply(self, when):
        turn = self.open_turn
        turn.reply_at = when
        turn.user_end = turn.silence_start
        self.open_turn = None

    def _record_interrupt(self, barge, when):
        self.interrupts.append({"at": _r(when), "turn": barge.target})
        barge.done = True
        if barge.target is not None:
            self.turns[barge.target - 1].interrupted = True

    def _latest_replied(self):
        for turn in reversed(self.turns):
            if turn.reply_at is not None:
                return turn
        return None

    # -- events
    def apply(self, ev, t):
        typ = ev["type"]
        if typ == "vad":
            self._vad(ev["speaking"], t)
        elif typ == "stt":
            self._stt(ev["text"], ev["final"], t)
        elif typ == "agent_audio":
            self._audio(ev["playing"], t)
        elif typ == "tool":
            self._tool(ev, t)
        elif typ == "config":
            for k in SETTING_KEYS:
                if k in ev:
                    self.settings[k] = float(ev[k])

    def _vad(self, speaking, t):
        if speaking:
            if self.user_speaking:
                return
            self.user_speaking = True
            if self.open_turn is None:
                self.open_turn = _Turn(len(self.turns) + 1)
                self.turns.append(self.open_turn)
            turn = self.open_turn
            turn.silence_start = None
            turn.user_end = None
            if self.agent_playing:
                if turn.barge is None:
                    turn.barge = _Barge(t, self.playing_target)
                elif not turn.barge.done:
                    turn.barge.onset = t
        else:
            if not self.user_speaking:
                return
            self.user_speaking = False
            if self.open_turn is not None:
                self.open_turn.silence_start = t
                self.open_turn.user_end = t

    def _stt(self, text, final, t):
        turn = self.open_turn
        if turn is None:
            return
        text = text.strip()
        if final:
            if text:
                turn.finals.append(text)
            turn.partial = None
            turn.last_stt_final = True
            turn.final_known_at = t
            if turn.barge is not None and not turn.barge.done and _is_real_speech(text):
                self._record_interrupt(turn.barge, t)
        else:
            turn.partial = text
            turn.last_stt_final = False

    def _audio(self, playing, t):
        if playing:
            if self.agent_playing:
                return
            self.agent_playing = True
            target = self._latest_replied()
            self.playing_target = target.n if target is not None else None
            if target is not None and target.first_audio is None and t >= target.reply_at - EPS:
                target.first_audio = t
        else:
            self.agent_playing = False

    def tool_check(self, ev):
        """Semantic tool checks (2.5). Returns an error code or None."""
        name, phase = ev["name"], ev["phase"]
        if phase == "start":
            if not self.turns:
                return "stray_tool"
            if name in self.open_tools:
                return "bad_tool"
        else:
            if name not in self.open_tools:
                return "stray_tool"
        return None

    def _tool(self, ev, t):
        name, phase = ev["name"], ev["phase"]
        if phase == "start":
            turn = self.turns[-1]
            self.open_tools[name] = (t, turn, ev["_line"])
            turn.tools.append(name)
        else:
            start_t, turn, _ = self.open_tools.pop(name)
            turn.tool_time += t - start_t


# ---------------------------------------------------------------- validation
def _check_fields(ev, settings):
    typ = ev["type"]
    if typ == "vad":
        return None if isinstance(ev.get("speaking"), bool) else "bad_field"
    if typ == "stt":
        ok = isinstance(ev.get("text"), str) and isinstance(ev.get("final"), bool)
        return None if ok else "bad_field"
    if typ == "agent_audio":
        return None if isinstance(ev.get("playing"), bool) else "bad_field"
    if typ == "tool":
        name = ev.get("name")
        ok = isinstance(name, str) and name != "" and ev.get("phase") in ("start", "end")
        return None if ok else "bad_field"
    if typ == "config":
        merged = dict(settings)
        for k, v in ev.items():
            if k in ("t", "type"):
                continue
            if k not in SETTING_KEYS or not _valid_setting(v):
                return "bad_config"
            merged[k] = v
        if merged["min_silence"] > merged["slow_silence"]:
            return "bad_config"
        return None
    return None  # end


def _normalise_lines(lines):
    if lines is None:
        return []
    if isinstance(lines, str):
        return lines.splitlines()
    try:
        return list(lines)
    except TypeError:
        return []


# ---------------------------------------------------------------- public API
def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict:
    settings = {"min_silence": min_silence, "slow_silence": slow_silence,
                "max_wait": max_wait, "interrupt_min": interrupt_min}
    for k, v in settings.items():
        if not _valid_setting(v):
            raise ValueError("%s must be a positive finite number" % k)
    if min_silence > slow_silence:
        raise ValueError("min_silence must not exceed slow_silence")
    settings = {k: float(v) for k, v in settings.items()}

    m = _Machine(settings)
    errors = []
    last_t = None
    end_t = None

    for idx, raw in enumerate(_normalise_lines(lines), start=1):
        if isinstance(raw, str):
            s = raw.strip()
            if s == "" or s.startswith("#"):
                continue
        else:
            s = None
        if end_t is not None:
            errors.append((idx, "after_end"))
            continue
        if s is None:
            errors.append((idx, "bad_json"))
            continue
        try:
            ev = json.loads(s)
        except (ValueError, RecursionError):
            errors.append((idx, "bad_json"))
            continue
        if not isinstance(ev, dict):
            errors.append((idx, "bad_json"))
            continue
        t = ev.get("t")
        if not _is_num(t) or not _finite(t) or t < 0:
            errors.append((idx, "bad_t"))
            continue
        t = float(t)
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in EVENT_TYPES:
            errors.append((idx, "bad_type"))
            continue
        code = _check_fields(ev, m.settings)
        if code:
            errors.append((idx, code))
            continue
        if last_t is not None and t < last_t:
            errors.append((idx, "out_of_order"))
            continue
        if typ == "tool":
            code = m.tool_check(ev)
            if code:
                errors.append((idx, code))
                continue
            ev["_line"] = idx

        # accept
        last_t = t
        m.fire_due(t, at_deadline=True)
        m.apply(ev, t)
        if typ == "end":
            end_t = t
        m.fire_due(t, at_deadline=False)

    effective_end = end_t if end_t is not None else last_t
    if effective_end is not None:
        m.fire_due(effective_end, at_deadline=True)

    for _name, (_start_t, _turn, line_no) in m.open_tools.items():
        errors.append((line_no, "stray_tool"))
    errors.sort(key=lambda e: e[0])

    return {
        "turns": [turn.to_dict() for turn in m.turns],
        "interrupts": m.interrupts,
        "errors": errors,
        "end": end_t,
    }


def _fmt(x):
    if x is None:
        return "-"
    try:
        return "%.3f" % float(x)
    except (TypeError, ValueError):
        return "-"


def _percentile(sorted_vals, p):
    k = -(-p * len(sorted_vals) // 100)  # ceil(p/100 * n) with integer arithmetic
    k = max(1, min(len(sorted_vals), k))
    return sorted_vals[k - 1]


def report(result: dict) -> str:
    if not isinstance(result, dict):
        result = {}

    def _seq(key):
        v = result.get(key)
        try:
            return list(v or [])
        except TypeError:
            return []

    turns = [t for t in _seq("turns") if isinstance(t, dict)]
    interrupts = _seq("interrupts")
    errors = _seq("errors")

    out = [
        "TURN REPORT",
        "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
        " #  reply_at  latency  tools  int  text",
    ]
    for t in turns:
        row = "%s  %s  %s  %s  %s  %s" % (
            str(t.get("n", "")).rjust(2),
            _fmt(t.get("reply_at")).rjust(8),
            _fmt(t.get("latency")).rjust(7),
            _fmt(t.get("tool_time", 0.0)).rjust(5),
            ("yes" if t.get("interrupted") else "no").ljust(3),
            " ".join(str(t.get("text") or "").splitlines()),
        )
        out.append(row)

    lats = sorted(float(t["latency"]) for t in turns
                  if _is_num(t.get("latency")) and _finite(t.get("latency")))
    if lats:
        out.append("latency p50: %s  p90: %s  max: %s" % (
            _fmt(_percentile(lats, 50)), _fmt(_percentile(lats, 90)), _fmt(lats[-1])))
    else:
        out.append("latency p50: -  p90: -  max: -")

    if errors:
        out.append("errors:")
        for e in errors:
            try:
                line, code = e[0], e[1]
            except (TypeError, IndexError, KeyError):
                continue
            out.append("  line %s: %s" % (line, code))

    return "\n".join(line.rstrip() for line in out) + "\n"
