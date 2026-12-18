"""turn_replay: replay a voice agent's JSON Lines event log into per-turn timing.

Standard library only. See SPEC.md / PLAN.md (clause ids B1..B27).
"""
import json
import math

_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
_SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
_BACKCHANNEL = {"yeah", "yep", "yes", "ok", "okay", "mhm", "hmm", "mm", "right",
                "sure", "uh-huh", "mm-hmm"}
# Two-word spellings of hyphenated fillers ("uh huh", "mm hmm").
_BACKCHANNEL_PAIRS = {("uh", "huh"), ("mm", "hmm")}
_DEFAULTS = {"min_silence": 0.5, "slow_silence": 1.2, "max_wait": 3.0, "interrupt_min": 0.3}
_EPS = 1e-9  # tolerance for deadline comparisons (float noise, e.g. 0.1 + 0.2)
_CLOSERS = "\"')]}\u201d\u2019\u00bb"


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _finite(x):
    try:
        return math.isfinite(float(x))
    except (OverflowError, ValueError, TypeError):
        return False


def _is_backchannel(text):
    s = text.lower()
    for ch in ",.!?":
        s = s.replace(ch, " ")
    toks = s.split()
    i = 0
    while i < len(toks):
        if tuple(toks[i:i + 2]) in _BACKCHANNEL_PAIRS:
            i += 2
        elif toks[i] in _BACKCHANNEL:
            i += 1
        else:
            return False
    return True


def _looks_finished(text):
    s = text.rstrip()
    while s and s[-1] in _CLOSERS:
        s = s[:-1].rstrip()
    return s.endswith((".", "?", "!"))


class _Turn:
    def __init__(self, n):
        self.n = n
        self.text = ""
        self.reply_at = None
        self.user_end = None
        self.first_audio = None
        self.latency = None
        self.tools = []
        self.tool_time = 0.0
        self.interrupted = False
        # private
        self.speaking = True
        self.finals = []
        self.partial = None
        self.last_stt_final = None
        self.last_final_text = ""
        self.floor = None

    def compute_text(self):
        parts = list(self.finals)
        if self.last_stt_final is False and self.partial:
            parts.append(self.partial)
        self.text = " ".join(parts)

    def public(self):
        return {
            "n": self.n,
            "text": self.text,
            "reply_at": self.reply_at,
            "user_end": self.user_end,
            "first_audio": self.first_audio,
            "latency": self.latency,
            "tools": list(self.tools),
            "tool_time": round(float(self.tool_time), 6),
            "interrupted": self.interrupted,
        }


class _Replayer:
    def __init__(self, settings):
        self.s = dict(settings)
        self.clock = None
        self.ended = False
        self.end_t = None
        self.turns = []
        self.open_turn = None
        self.last_replied = None
        self.user_speaking = False
        self.agent_playing = False
        self.audio_owner = None
        self.episode_interrupted = False
        self.overlap_start = None
        self.overlap_floor = None
        self.open_tools = {}
        self.interrupts = []
        self.errors = []

    # ---- timers ---------------------------------------------------------
    def _reply_deadline(self):
        tr = self.open_turn
        if tr is None or tr.speaking or tr.user_end is None:
            return None
        if tr.last_stt_final is True:
            if _looks_finished(tr.last_final_text):
                silence = self.s["min_silence"]
            else:
                silence = self.s["slow_silence"]
        else:
            silence = self.s["max_wait"]
        d = tr.user_end + silence
        if tr.floor is not None and tr.floor > d:
            d = tr.floor
        return d

    def _overlap_deadline(self):
        if self.overlap_start is None or self.episode_interrupted:
            return None
        d = self.overlap_start + self.s["interrupt_min"]
        if self.overlap_floor is not None and self.overlap_floor > d:
            d = self.overlap_floor
        return d

    def _fire_timers(self, t):
        while True:
            rd = self._reply_deadline()
            od = self._overlap_deadline()
            rd_due = rd is not None and rd <= t + _EPS
            od_due = od is not None and od <= t + _EPS
            if rd_due and (not od_due or rd <= od + _EPS):
                tr = self.open_turn
                tr.reply_at = round(rd, 6)
                tr.compute_text()
                self.open_turn = None
                self.last_replied = tr
            elif od_due:
                self._interrupt(od)
            else:
                return

    def _interrupt(self, at):
        owner = self.audio_owner
        self.interrupts.append({"at": round(at, 6),
                                "turn": owner.n if owner is not None else None})
        if owner is not None:
            owner.interrupted = True
        self.episode_interrupted = True
        self.overlap_start = None
        self.overlap_floor = None

    # ---- per line -------------------------------------------------------
    def line(self, lineno, raw):
        if not isinstance(raw, str):
            return "bad_json"
        st = raw.lstrip("\ufeff").strip()
        if not st or st.startswith("#"):
            return None
        try:
            ev = json.loads(st)
        except (ValueError, RecursionError):
            return "bad_json"
        if not isinstance(ev, dict):
            return "bad_json"
        t = ev.get("t")
        if not _is_num(t) or not _finite(t) or t < 0:
            return "bad_t"
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in _TYPES:
            return "bad_type"
        if self.ended:
            return "after_end"
        if self.clock is not None and t < self.clock:
            return "out_of_order"
        err = self._check_fields(typ, ev)
        if err:
            return err
        new_settings = None
        if typ == "config":
            new_settings = self._check_config(ev)
            if new_settings is None:
                return "bad_config"
        if typ == "tool":
            # Judged as if due timers had fired, but a rejected tool line,
            # like every other rejected line, changes no state.
            err = self._check_tool(ev, t)
            if err:
                return err
        # advance
        self.clock = t
        self._fire_timers(t)
        self._apply(typ, ev, t, new_settings)
        return None

    def _check_fields(self, typ, ev):
        if typ == "vad":
            ok = isinstance(ev.get("speaking"), bool)
        elif typ == "stt":
            ok = isinstance(ev.get("text"), str) and isinstance(ev.get("final"), bool)
        elif typ == "agent_audio":
            ok = isinstance(ev.get("playing"), bool)
        elif typ == "tool":
            name = ev.get("name")
            ok = isinstance(name, str) and name != "" and isinstance(ev.get("phase"), str)
        else:
            ok = True
        return None if ok else "bad_field"

    def _check_config(self, ev):
        merged = dict(self.s)
        for k, v in ev.items():
            if k in ("t", "type"):
                continue
            if k not in _SETTINGS:
                return None
            if not _is_num(v) or not _finite(v) or v <= 0:
                return None
            merged[k] = v
        if merged["min_silence"] > merged["slow_silence"]:
            return None
        return merged

    def _check_tool(self, ev, t):
        phase = ev["phase"]
        name = ev["name"]
        if phase not in ("start", "end"):
            return "bad_tool"
        if phase == "start":
            if name in self.open_tools:
                return "bad_tool"
            if self.last_replied is None:
                rd = self._reply_deadline()
                if rd is None or rd > t + _EPS:
                    return "stray_tool"
        else:
            if name not in self.open_tools:
                return "stray_tool"
        return None

    def _apply(self, typ, ev, t, new_settings):
        if typ == "vad":
            if ev["speaking"]:
                if self.user_speaking:
                    return
                self.user_speaking = True
                if self.open_turn is not None:
                    self.open_turn.speaking = True
                    self.open_turn.user_end = None
                else:
                    tr = _Turn(len(self.turns) + 1)
                    self.turns.append(tr)
                    self.open_turn = tr
                if self.agent_playing and self.overlap_start is None:
                    self.overlap_start = t
                    self.overlap_floor = t
            else:
                if not self.user_speaking:
                    return
                self.user_speaking = False
                tr = self.open_turn
                if tr is not None:
                    tr.speaking = False
                    tr.user_end = t
                    tr.floor = t
                self.overlap_start = None
                self.overlap_floor = None
        elif typ == "stt":
            tr = self.open_turn
            if tr is None:
                return
            text = ev["text"].strip()
            if ev["final"]:
                if text:
                    tr.finals.append(text)
                tr.partial = None
                tr.last_stt_final = True
                tr.last_final_text = text
            else:
                tr.partial = text
                tr.last_stt_final = False
            if not tr.speaking:
                tr.floor = t
            if (ev["final"] and self.agent_playing and not self.episode_interrupted
                    and not _is_backchannel(text)):
                self._interrupt(t)
        elif typ == "agent_audio":
            if ev["playing"]:
                if self.agent_playing:
                    return
                self.agent_playing = True
                self.audio_owner = self.last_replied
                self.episode_interrupted = False
                owner = self.audio_owner
                if owner is not None and owner.first_audio is None:
                    owner.first_audio = t
                    if owner.user_end is not None:
                        owner.latency = round(t - owner.user_end, 6)
                if self.user_speaking:
                    self.overlap_start = t
                    self.overlap_floor = t
            else:
                if not self.agent_playing:
                    return
                self.agent_playing = False
                self.overlap_start = None
                self.overlap_floor = None
        elif typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                tr = self.last_replied
                tr.tools.append(name)
                self.open_tools[name] = (t, tr)
            else:
                start, tr = self.open_tools.pop(name)
                tr.tool_time += t - start
        elif typ == "config":
            self.s = new_settings
            if self.open_turn is not None and not self.open_turn.speaking:
                self.open_turn.floor = t
            if self.overlap_start is not None:
                self.overlap_floor = t
        elif typ == "end":
            self.ended = True
            self.end_t = t

    def finish(self):
        t_final = self.end_t if self.end_t is not None else self.clock
        if t_final is not None:
            for start, tr in self.open_tools.values():
                tr.tool_time += t_final - start
        if self.open_turn is not None:
            self.open_turn.compute_text()
        return {
            "turns": [tr.public() for tr in self.turns],
            "interrupts": list(self.interrupts),
            "errors": list(self.errors),
            "end": self.end_t,
        }


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    """Replay an event log (list of JSON Lines strings) into turns, interrupts, errors."""
    given = {"min_silence": min_silence, "slow_silence": slow_silence,
             "max_wait": max_wait, "interrupt_min": interrupt_min}
    settings = {}
    for k, v in given.items():
        # Never crash: an unusable setting falls back to its default.
        settings[k] = v if (_is_num(v) and _finite(v) and v > 0) else _DEFAULTS[k]
    r = _Replayer(settings)
    try:
        items = list(lines) if lines is not None else []
    except TypeError:
        items = []
    for i, raw in enumerate(items, start=1):
        code = r.line(i, raw)
        if code:
            r.errors.append((i, code))
    return r.finish()


def _fmt(x):
    if x is None:
        return "-"
    return f"{x:.3f}"


def report(result):
    """Render a replay() result as the TURN REPORT text."""
    turns = result.get("turns", [])
    interrupts = result.get("interrupts", [])
    errors = result.get("errors", [])
    out = [
        "TURN REPORT",
        f"turns: {len(turns)}  interrupts: {len(interrupts)}  errors: {len(errors)}",
        " #  reply_at  latency  tools  int  text",
    ]
    lats = []
    for tr in turns:
        text = str(tr.get("text", "")).replace("\r", " ").replace("\n", " ")
        yn = "yes" if tr.get("interrupted") else "no"
        row = (f"{tr.get('n')!s:>2}  {_fmt(tr.get('reply_at')):>8}  "
               f"{_fmt(tr.get('latency')):>7}  {_fmt(tr.get('tool_time') or 0.0):>5}  "
               f"{yn:<3}  {text}")
        out.append(row.rstrip())
        if tr.get("latency") is not None:
            lats.append(tr["latency"])
    if lats:
        v = sorted(lats)
        n = len(v)

        def pct(p):
            return v[max(0, (p * n + 99) // 100 - 1)]

        out.append(f"latency p50: {_fmt(pct(50))}  p90: {_fmt(pct(90))}  max: {_fmt(v[-1])}")
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append(f"  line {ln}: {code}")
    return "\n".join(out) + "\n"
