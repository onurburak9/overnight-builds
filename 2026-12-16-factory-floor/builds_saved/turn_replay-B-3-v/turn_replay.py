"""turn_replay: replay a voice agent's JSON Lines event log into per-turn timing.

Standard library only. See SPEC.md (brief) and PLAN.md (decisions D1..D27).
"""

import json
import math

EPS = 1e-9
TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
BACKCHANNEL = {"yeah", "yes", "yep", "ok", "okay", "mhm", "mm", "hmm", "uh", "huh",
               "um", "right", "sure"}


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _is_real(text):
    if not isinstance(text, str):
        return False
    cleaned = "".join(c if (c.isalnum() or c in " '") else " " for c in text.lower())
    words = cleaned.split()
    return any(w not in BACKCHANNEL for w in words)


class _Turn:
    def __init__(self, n):
        self.n = n
        self.finals = []          # all final texts, raw (for "looks finished")
        self.last_partial = None
        self.user_end = None
        self.reply_at = None
        self.first_audio = None
        self.tools = []
        self.tool_time = 0.0
        self.interrupted = False
        self.deadline = None

    @property
    def decided(self):
        return self.reply_at is not None

    def emit(self):
        texts = [f.strip() for f in self.finals if f.strip()]
        if texts:
            text = " ".join(texts)
        elif self.finals:
            text = ""
        else:
            text = (self.last_partial or "").strip()
        latency = None
        if self.first_audio is not None and self.user_end is not None:
            latency = round(self.first_audio - self.user_end, 6)
        return {
            "n": self.n,
            "text": text,
            "reply_at": None if self.reply_at is None else round(self.reply_at, 6),
            "user_end": self.user_end,
            "first_audio": self.first_audio,
            "latency": latency,
            "tools": list(self.tools),
            "tool_time": round(self.tool_time, 6),
            "interrupted": self.interrupted,
        }


class _Replayer:
    def __init__(self, settings):
        self.s = dict(settings)
        self.clock = None
        self.ended = False
        self.end_t = None
        self.user_speaking = False
        self.agent_playing = False
        self.turns = []
        self.open_tools = {}
        self.episode = None
        self.interrupts = []
        self.errors = []

    @property
    def cur(self):
        return self.turns[-1] if self.turns else None

    # ------------------------------------------------------------ timing
    def _silence(self, turn):
        if turn.finals:
            last = turn.finals[-1].rstrip()
            s = self.s["min_silence"] if last and last[-1] in ".?!" else self.s["slow_silence"]
        else:
            s = self.s["max_wait"]
        return min(s, self.s["max_wait"])

    def _fire(self, t):
        cur = self.cur
        if cur is not None and cur.deadline is not None and cur.deadline <= t + EPS:
            cur.reply_at = cur.deadline
            cur.deadline = None

    # ------------------------------------------------------------ interrupts
    def _decided_turn(self):
        for turn in reversed(self.turns):
            if turn.decided:
                return turn
        return None

    def _open_episode(self, t):
        d = self._decided_turn()
        self.episode = {"at": t, "turn": d.n if d else None, "min": self.s["interrupt_min"],
                        "counted": False, "open": True, "eligible": True}

    def _count(self, ep):
        if ep["counted"]:
            return
        ep["counted"] = True
        self.interrupts.append({"at": ep["at"], "turn": ep["turn"]})
        if ep["turn"] is not None:
            for turn in self.turns:
                if turn.n == ep["turn"]:
                    turn.interrupted = True

    def _close_episode(self, t, keep_eligible):
        ep = self.episode
        if ep is None:
            return
        if ep["open"]:
            ep["open"] = False
            if t - ep["at"] >= ep["min"] - EPS:
                self._count(ep)
        ep["eligible"] = keep_eligible
        if not keep_eligible:
            self.episode = None

    # ------------------------------------------------------------ events
    def handle(self, i, ev, t, typ):
        if typ == "vad":
            if ev["speaking"]:
                if self.user_speaking:
                    return
                cur = self.cur
                if cur is not None and cur.deadline is not None:
                    cur.deadline = None
                else:
                    self.turns.append(_Turn(len(self.turns) + 1))
                self.user_speaking = True
                self.episode = None  # previous eligibility window ends
                if self.agent_playing:
                    self._open_episode(t)
            else:
                if not self.user_speaking:
                    return
                self.user_speaking = False
                cur = self.cur
                cur.user_end = t
                cur.deadline = t + self._silence(cur)
                ep = self.episode
                self._close_episode(t, keep_eligible=ep is not None and (
                    self.agent_playing or not ep["open"]))
        elif typ == "stt":
            text, final = ev["text"], ev["final"]
            cur = self.cur
            if cur is not None and not cur.decided:
                if final:
                    cur.finals.append(text)
                    if cur.deadline is not None and cur.user_end is not None:
                        ue = cur.user_end
                        cur.deadline = min(ue + self.s["max_wait"],
                                           max(t, ue + self._silence(cur)))
                else:
                    cur.last_partial = text
            elif (final and cur is not None and cur.decided and not self.user_speaking
                  and not cur.finals and text.strip()):
                cur.finals.append(text)  # text only; the decision is not revisited
            ep = self.episode
            if final and ep is not None and ep["eligible"] and _is_real(text):
                self._count(ep)
        elif typ == "agent_audio":
            if ev["playing"]:
                if self.agent_playing:
                    return
                self.agent_playing = True
                d = self._decided_turn()
                if d is not None and d.first_audio is None and d.reply_at <= t + EPS:
                    d.first_audio = t
                if self.user_speaking:
                    self._open_episode(t)
            else:
                if not self.agent_playing:
                    return
                self.agent_playing = False
                ep = self.episode
                if ep is not None:
                    # a real final for this utterance may still arrive (it often lags)
                    self._close_episode(t, keep_eligible=ep["open"] or ep["eligible"])
        elif typ == "tool":
            name, phase = ev["name"], ev["phase"]
            if name == "" or phase not in ("start", "end"):
                self.errors.append((i, "bad_tool"))
            elif phase == "start":
                if self.cur is None:
                    self.errors.append((i, "stray_tool"))
                elif name in self.open_tools:
                    self.errors.append((i, "bad_tool"))
                else:
                    self.open_tools[name] = (t, self.cur)
                    self.cur.tools.append(name)
            else:
                if name not in self.open_tools:
                    self.errors.append((i, "stray_tool"))
                else:
                    start, turn = self.open_tools.pop(name)
                    turn.tool_time += t - start
        elif typ == "config":
            new = dict(self.s)
            for k, v in ev.items():
                if k in ("t", "type"):
                    continue
                if k not in SETTINGS or not _is_num(v) or v <= 0:
                    self.errors.append((i, "bad_config"))
                    return
                new[k] = v
            if new["slow_silence"] < new["min_silence"]:
                self.errors.append((i, "bad_config"))
                return
            self.s = new
        elif typ == "end":
            self.ended = True
            self.end_t = t

    def line(self, i, raw):
        if not isinstance(raw, str):
            self.errors.append((i, "bad_json"))
            return
        s = raw.strip()
        if not s or s.startswith("#"):
            return
        try:
            ev = json.loads(s)
        except Exception:
            self.errors.append((i, "bad_json"))
            return
        if not isinstance(ev, dict):
            self.errors.append((i, "bad_json"))
            return
        t = ev.get("t")
        if not _is_num(t) or t < 0:
            self.errors.append((i, "bad_t"))
            return
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in TYPES:
            self.errors.append((i, "bad_type"))
            return
        if not self._fields_ok(ev, typ):
            self.errors.append((i, "bad_field"))
            return
        if self.ended:
            self.errors.append((i, "after_end"))
            return
        if self.clock is not None and t < self.clock:
            self.errors.append((i, "out_of_order"))
            return
        self.clock = t
        self._fire(t)
        self.handle(i, ev, t, typ)

    @staticmethod
    def _fields_ok(ev, typ):
        if typ == "vad":
            return isinstance(ev.get("speaking"), bool)
        if typ == "stt":
            return isinstance(ev.get("text"), str) and isinstance(ev.get("final"), bool)
        if typ == "agent_audio":
            return isinstance(ev.get("playing"), bool)
        if typ == "tool":
            return isinstance(ev.get("name"), str) and isinstance(ev.get("phase"), str)
        return True

    def finish(self):
        H = self.end_t if self.ended else self.clock
        if H is not None:
            self._fire(H)
            for name, (start, turn) in list(self.open_tools.items()):
                if H >= start:
                    turn.tool_time += H - start
            self.open_tools = {}
            if self.episode is not None and self.episode["open"]:
                self._close_episode(H, keep_eligible=False)
        return {
            "turns": [turn.emit() for turn in self.turns],
            "interrupts": list(self.interrupts),
            "errors": [tuple(e) for e in self.errors],
            "end": self.end_t if self.ended else None,
        }


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict:
    """Replay an event log (list of JSON Lines strings) and return per-turn timing."""
    settings = {"min_silence": min_silence, "slow_silence": slow_silence,
                "max_wait": max_wait, "interrupt_min": interrupt_min}
    for k, v in settings.items():
        if not _is_num(v) or v <= 0:
            raise ValueError(f"{k} must be a finite number > 0, got {v!r}")
    if slow_silence < min_silence:
        raise ValueError("slow_silence must be >= min_silence")
    r = _Replayer(settings)
    if isinstance(lines, str):
        lines = lines.splitlines()
    try:
        items = list(lines) if lines is not None else []
    except Exception:
        items = []
    for idx, raw in enumerate(items, start=1):
        try:
            r.line(idx, raw)
        except Exception:  # never crash (B18); should not happen
            r.errors.append((idx, "bad_field"))
    return r.finish()


def _fmt(x):
    if x is None or not _is_num(x):
        return "-"
    return f"{x:.3f}"


def _pct(vals, p):
    n = len(vals)
    k = -(-p * n // 100)  # ceil(p*n/100)
    return vals[max(k, 1) - 1]


def report(result: dict) -> str:
    """Format a replay() result as the TURN REPORT text (returned, not printed)."""
    result = result if isinstance(result, dict) else {}
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    out = ["TURN REPORT",
           f"turns: {len(turns)}  interrupts: {len(interrupts)}  errors: {len(errors)}",
           " #  reply_at  latency  tools  int  text"]
    lats = []
    for turn in turns:
        if not isinstance(turn, dict):
            continue
        lat = turn.get("latency")
        if _is_num(lat):
            lats.append(lat)
        n = turn.get("n")
        tt = turn.get("tool_time")
        row = (f"{'' if n is None else n!s:>2}  {_fmt(turn.get('reply_at')):>8}  "
               f"{_fmt(lat):>7}  {_fmt(0.0 if tt is None else tt):>5}  "
               f"{'yes' if turn.get('interrupted') else 'no':<3}  {' '.join(str(turn.get('text') or '').split())}")
        out.append(row.rstrip())
    if lats:
        v = sorted(lats)
        out.append(f"latency p50: {_fmt(_pct(v, 50))}  p90: {_fmt(_pct(v, 90))}  "
                   f"max: {_fmt(v[-1])}")
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for e in errors:
            try:
                i, code = e
            except Exception:
                i, code = "?", str(e)
            out.append(f"  line {i}: {code}")
    return "\n".join(out)
