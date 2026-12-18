"""turn_replay: replay a voice agent's JSONL event log and report per-turn timing.

Standard library only.  See SPEC.md for the brief.  Decisions where the brief is
silent are documented next to the code that implements them.
"""

import json
import math

__all__ = ["replay", "report"]

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
FINISHED_PUNCT = (".", "?", "!")
# Short acknowledgements that are not "something real" when said over the agent.
BACKCHANNEL = frozenset({
    "yeah", "yea", "yes", "yep", "yup", "ok", "okay", "k", "uh", "huh", "uh-huh",
    "uhhuh", "mhm", "mm", "mmm", "hmm", "hm", "right", "sure", "alright", "ah",
    "oh", "um", "umm", "cool", "got", "it", "i", "see",
})
_EPS = 1e-9


def _clean(x):
    """Remove float noise from derived times (e.g. 1.2 + 0.5)."""
    return None if x is None else round(x, 9)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _is_backchannel(text):
    words = []
    for raw in text.lower().split():
        w = raw.strip(".,!?;:\"'()-…")
        if w:
            words.append(w)
    return all(w in BACKCHANNEL for w in words)  # empty text is not "real" either


class _Replayer:
    def __init__(self, settings):
        self.s = dict(settings)
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None
        self.last_t = None
        # user / turn state
        self.speaking = False
        self.turn = None            # open turn (not yet replied), internal dict
        self.user_end = None        # time of last vad stop in the open turn
        self.deadline = None        # pending reply time for the open turn
        # agent / interrupt state
        self.playing = False
        self.overlap_start = None   # start of current user-over-agent overlap
        self.barge = False          # user has spoken over the current playback
        self.interrupted_play = False  # one interrupt per agent playback
        # tools: name -> (start_t, turn dict or None)
        self.open_tools = {}

    # ---------------- timers ----------------
    def _interrupt_due(self):
        if self.overlap_start is None or self.interrupted_play:
            return None
        return self.overlap_start + self.s["interrupt_min"]

    def _advance(self, t):
        """Fire timers that are due at or before time t (t=None: fire all)."""
        while True:
            it = self._interrupt_due()
            dl = self.deadline
            cands = []
            if it is not None and (t is None or it <= t + _EPS):
                cands.append((it, 0))
            if dl is not None and (t is None or dl <= t + _EPS):
                cands.append((dl, 1))
            if not cands:
                return
            when, kind = min(cands)
            if kind == 0:
                self._interrupt(when)
            else:
                self._reply(when)

    def _reply(self, when):
        turn = self.turn
        turn["reply_at"] = _clean(when)
        turn["user_end"] = _clean(self.user_end)
        self.turn = None
        self.deadline = None
        self.user_end = None

    def _interrupt(self, when):
        self.interrupted_play = True
        self.overlap_start = None
        target = None
        for tr in reversed(self.turns):
            if tr["reply_at"] is not None:
                target = tr
                break
        if target is not None:
            target["interrupted"] = True
        self.interrupts.append({"at": _clean(when), "turn": target["n"] if target else None})

    def _recompute_deadline(self, t):
        if self.turn is None or self.speaking or self.user_end is None:
            self.deadline = None
            return
        kind, text = self.turn["_last_stt"]
        if kind == "final":
            if text.rstrip().endswith(FINISHED_PUNCT):
                wait = self.s["min_silence"]
            else:
                wait = self.s["slow_silence"]
        else:  # only a partial transcript (or none at all)
            wait = self.s["max_wait"]
        wait = min(wait, self.s["max_wait"])
        self.deadline = max(self.user_end + wait, t)

    def _update_overlap(self, t):
        if self.speaking and self.playing:
            if self.overlap_start is None and not self.interrupted_play:
                self.overlap_start = t
            self.barge = True
        else:
            self.overlap_start = None

    # ---------------- events ----------------
    def ev_vad(self, t, ev):
        sp = ev.get("speaking")
        if not isinstance(sp, bool):
            return "bad_field"
        if sp and not self.speaking:
            self.speaking = True
            if self.turn is None:
                self.turn = {
                    "n": len(self.turns) + 1, "text": "", "reply_at": None,
                    "user_end": None, "first_audio": None, "latency": None,
                    "tools": [], "tool_time": 0.0, "interrupted": False,
                    "_finals": [], "_partial": None, "_last_stt": ("none", ""),
                }
                self.turns.append(self.turn)
            self.deadline = None
        elif not sp and self.speaking:
            self.speaking = False
            self.user_end = t
            self._recompute_deadline(t)
        self._update_overlap(t)
        return None

    def ev_stt(self, t, ev):
        text, final = ev.get("text"), ev.get("final")
        if not isinstance(text, str) or not isinstance(final, bool):
            return "bad_field"
        if self.turn is not None:
            if final:
                if text.strip():
                    self.turn["_finals"].append(text.strip())
                self.turn["_partial"] = None
            else:
                self.turn["_partial"] = text.strip()
            self.turn["_last_stt"] = ("final" if final else "partial", text)
            self._recompute_deadline(t)
        if final and self.playing and self.barge and not self.interrupted_play \
                and not _is_backchannel(text):
            self._interrupt(t)
        return None

    def ev_agent_audio(self, t, ev):
        pl = ev.get("playing")
        if not isinstance(pl, bool):
            return "bad_field"
        if pl and not self.playing:
            self.playing = True
            self.barge = False
            self.interrupted_play = False
            if self.turns:
                last = self.turns[-1]
                if last["reply_at"] is not None and last["first_audio"] is None:
                    last["first_audio"] = _clean(t)
                    last["latency"] = _clean(t - last["user_end"])
        elif not pl and self.playing:
            self.playing = False
            self.barge = False
        self._update_overlap(t)
        return None

    def ev_tool(self, t, ev):
        name, phase = ev.get("name"), ev.get("phase")
        if not isinstance(name, str) or not name or phase not in ("start", "end"):
            return "bad_tool"
        if phase == "start":
            if name in self.open_tools:
                return "stray_tool"
            owner = self.turns[-1] if self.turns else None
            if owner is not None:
                owner["tools"].append(name)
            self.open_tools[name] = (t, owner)
        else:
            if name not in self.open_tools:
                return "stray_tool"
            self._close_tool(name, t)
        return None

    def _close_tool(self, name, t):
        start, owner = self.open_tools.pop(name)
        if owner is not None:
            owner["tool_time"] = _clean(owner["tool_time"] + (t - start))

    def ev_config(self, t, ev):
        new = dict(self.s)
        for k, v in ev.items():
            if k in ("t", "type"):
                continue
            if k not in SETTINGS or not _is_num(v) or v <= 0:
                return "bad_config"
            new[k] = float(v)
        if new["min_silence"] > new["slow_silence"]:
            return "bad_config"
        self.s = new
        self._recompute_deadline(t)
        return None

    # ---------------- driver ----------------
    def feed(self, lineno, raw):
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        s = raw.strip() if isinstance(raw, str) else None
        if s is not None and (not s or s.startswith("#")):
            return
        if self.end is not None:
            self.errors.append((lineno, "after_end"))
            return
        if s is None:
            self.errors.append((lineno, "bad_json"))
            return
        try:
            ev = json.loads(s)
        except (ValueError, RecursionError):
            ev = None
        if not isinstance(ev, dict):
            self.errors.append((lineno, "bad_json"))
            return
        t = ev.get("t")
        if not _is_num(t) or t < 0:
            self.errors.append((lineno, "bad_t"))
            return
        typ = ev.get("type")
        if typ not in TYPES:
            self.errors.append((lineno, "bad_type"))
            return
        if self.last_t is not None and t < self.last_t:
            self.errors.append((lineno, "out_of_order"))
            return
        t = float(t)
        self._advance(t)
        if typ == "end":
            self.last_t = t
            self.end = t
            self._finish(t)
            return
        err = getattr(self, "ev_" + typ)(t, ev)
        if err:
            self.errors.append((lineno, err))
        else:
            self.last_t = t

    def _finish(self, end_t):
        if end_t is not None:
            self._advance(end_t)
            for name in list(self.open_tools):
                self._close_tool(name, end_t)
        else:
            self._advance(None)

    def result(self):
        if self.end is None:
            self._finish(None)
        turns = []
        for tr in self.turns:
            text = " ".join(tr["_finals"]) if tr["_finals"] else (tr["_partial"] or "")
            turns.append({
                "n": tr["n"], "text": text, "reply_at": tr["reply_at"],
                "user_end": tr["user_end"], "first_audio": tr["first_audio"],
                "latency": tr["latency"], "tools": list(tr["tools"]),
                "tool_time": tr["tool_time"], "interrupted": tr["interrupted"],
            })
        return {"turns": turns, "interrupts": list(self.interrupts),
                "errors": list(self.errors), "end": self.end}


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict:
    """Replay a JSONL event log (list of strings) and return turns/interrupts/errors."""
    r = _Replayer({"min_silence": float(min_silence), "slow_silence": float(slow_silence),
                   "max_wait": float(max_wait), "interrupt_min": float(interrupt_min)})
    if isinstance(lines, str):
        lines = lines.splitlines()
    for i, raw in enumerate(lines or [], start=1):
        try:
            r.feed(i, raw)
        except Exception:  # never crash on a bad log line
            r.errors.append((i, "bad_field"))
    return r.result()


def _fmt(x, width):
    return f"{'-' if x is None else format(x, '.3f'):>{width}}"


def _pct(sorted_vals, q):
    # nearest-rank percentile
    k = max(1, math.ceil(q * len(sorted_vals)))
    return sorted_vals[k - 1]


def report(result: dict) -> str:
    turns = result.get("turns", [])
    interrupts = result.get("interrupts", [])
    errors = result.get("errors", [])
    out = ["TURN REPORT",
           f"turns: {len(turns)}  interrupts: {len(interrupts)}  errors: {len(errors)}",
           f"{'#':>2}  {'reply_at':>8}  {'latency':>7}  {'tools':>5}  {'int':<3}  text"]
    for tr in turns:
        row = (f"{tr['n']:>2}  {_fmt(tr.get('reply_at'), 8)}  {_fmt(tr.get('latency'), 7)}  "
               f"{_fmt(tr.get('tool_time') or 0.0, 5)}  "
               f"{'yes' if tr.get('interrupted') else 'no':<3}  {tr.get('text', '')}")
        out.append(row.rstrip())
    lats = sorted(tr["latency"] for tr in turns if tr.get("latency") is not None)
    if lats:
        out.append(f"latency p50: {_pct(lats, 0.5):.3f}  p90: {_pct(lats, 0.9):.3f}  "
                   f"max: {lats[-1]:.3f}")
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append(f"  line {ln}: {code}")
    return "\n".join(out)
