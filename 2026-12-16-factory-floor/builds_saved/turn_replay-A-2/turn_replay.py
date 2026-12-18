"""Replay a voice agent's JSONL event log: end-of-turn detection, barge-in and latency."""

import json
import math

EVENT_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
CONFIG_KEYS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
BACKCHANNEL = {"yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"}


def _is_num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    if isinstance(v, float) and not math.isfinite(v):
        return False
    return True


def _words(text):
    out = []
    for piece in text.split():
        w = piece.lower().strip(",.?!")
        if w:
            out.append(w)
    return out


def _content_count(text):
    return sum(1 for w in _words(text) if w not in BACKCHANNEL)


def _check_fields(obj):
    typ = obj["type"]
    if typ == "vad":
        return isinstance(obj.get("speaking"), bool)
    if typ == "stt":
        return isinstance(obj.get("text"), str) and isinstance(obj.get("final"), bool)
    if typ == "agent_audio":
        return isinstance(obj.get("playing"), bool)
    if typ == "tool":
        name = obj.get("name")
        phase = obj.get("phase")
        return (isinstance(name, str) and name != ""
                and isinstance(phase, str) and phase in ("start", "end"))
    return True


class _Replayer:
    def __init__(self, params):
        self.p = dict(params)
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None
        self.accepted = 0
        self.last_t = None
        # user side
        self.vad_on = False
        self.vad_off = 0
        self.vad_on_time = None
        self.buffer = []
        self.partial = None
        # agent side
        self.playing = False
        self.playback_start = None
        self.playback_interrupted = False
        self.playback_turn = None
        # tools of the latest turn: name -> start time
        self.open_tools = {}

    # ----- timers -----
    def _reply_due(self):
        """Return (due, text) for the reply timer, or None."""
        if self.vad_on:
            return None
        if self.buffer:
            last = self.buffer[-1]
            silence = self.p["min_silence"] if last.endswith((".", "?", "!")) else self.p["slow_silence"]
            return self.vad_off + silence, " ".join(self.buffer)
        if self.partial is not None and _words(self.partial):
            return self.vad_off + self.p["max_wait"], self.partial.strip()
        return None

    def _interrupt_due(self):
        if self.playing and not self.playback_interrupted and self.vad_on:
            return max(self.vad_on_time, self.playback_start) + self.p["interrupt_min"]
        return None

    def _fire_timers(self, t, final_now=False):
        while True:
            idue = self._interrupt_due()
            r = self._reply_due()
            rdue = None
            if r is not None:
                rdue = r[0]
                if final_now and rdue <= t:
                    rdue = t  # R4
            cands = []
            if idue is not None and idue <= t:
                cands.append((idue, 0))
            if rdue is not None and rdue <= t:
                cands.append((rdue, 1))
            if not cands:
                return
            due, kind = min(cands)
            if kind == 0:
                self._interrupt(due)
            else:
                self._reply(due, r[1])

    def _interrupt(self, at):
        self.playback_interrupted = True
        n = self.playback_turn
        self.interrupts.append({"at": at, "turn": n})
        if n is not None:
            self.turns[n - 1]["interrupted"] = True

    def _reply(self, at, text):
        turn = {
            "n": len(self.turns) + 1,
            "text": text,
            "reply_at": at,
            "user_end": self.vad_off,
            "first_audio": None,
            "latency": None,
            "tools": [],
            "tool_time": 0.0,
            "interrupted": False,
        }
        self.turns.append(turn)
        self.open_tools = {}
        self.buffer = []
        self.partial = None

    # ----- lines -----
    def line(self, lineno, raw):
        s = raw.strip()
        if not s or s.startswith("#"):
            return
        try:
            obj = json.loads(s)
        except Exception:
            self.errors.append((lineno, "bad_json"))
            return
        if not isinstance(obj, dict):
            self.errors.append((lineno, "bad_json"))
            return
        t = obj.get("t")
        if "t" not in obj or not _is_num(t) or t < 0:
            self.errors.append((lineno, "bad_t"))
            return
        typ = obj.get("type")
        if not isinstance(typ, str) or typ not in EVENT_TYPES:
            self.errors.append((lineno, "bad_type"))
            return
        if not _check_fields(obj):
            self.errors.append((lineno, "bad_field"))
            return
        if self.end is not None:
            self.errors.append((lineno, "after_end"))
            return
        if self.last_t is not None and t < self.last_t:
            self.errors.append((lineno, "out_of_order"))
            return
        if typ == "config":
            if not self._config_ok(obj):
                self.errors.append((lineno, "bad_config"))
                return
        self._event(lineno, t, typ, obj)

    def _config_ok(self, obj):
        if self.accepted != 0:
            return False
        for k, v in obj.items():
            if k in ("t", "type"):
                continue
            if k not in CONFIG_KEYS:
                return False
            if not _is_num(v) or not v > 0:
                return False
        return True

    def _event(self, lineno, t, typ, obj):
        self.accepted += 1
        self.last_t = t
        self._fire_timers(t)
        final_now = False
        if typ == "config":
            for k in CONFIG_KEYS:
                if k in obj:
                    self.p[k] = obj[k]
        elif typ == "end":
            self.end = t
        elif typ == "vad":
            sp = obj["speaking"]
            if sp != self.vad_on:
                self.vad_on = sp
                if sp:
                    self.vad_on_time = t
                else:
                    self.vad_off = t
        elif typ == "agent_audio":
            pl = obj["playing"]
            if pl != self.playing:
                self.playing = pl
                if pl:
                    self.playback_start = t
                    self.playback_interrupted = False
                    self.playback_turn = None
                    if self.turns:
                        turn = self.turns[-1]
                        if turn["first_audio"] is None and t >= turn["reply_at"]:
                            turn["first_audio"] = t
                            turn["latency"] = t - turn["user_end"]
                            for st in self.open_tools.values():
                                turn["tool_time"] += t - st
                            self.open_tools = {}
                            self.playback_turn = turn["n"]
                else:
                    self.playback_start = None
                    self.playback_interrupted = False
                    self.playback_turn = None
        elif typ == "stt":
            text = obj["text"]
            final = obj["final"]
            handle = True
            if self.playing and not self.playback_interrupted:
                if _content_count(text) >= 2:
                    self._interrupt(t)
                else:
                    handle = False
            if handle:
                if final:
                    st = text.strip()
                    if st:
                        self.buffer.append(st)
                    self.partial = None
                    final_now = True
                else:
                    self.partial = text
        elif typ == "tool":
            name = obj["name"]
            phase = obj["phase"]
            if not self.turns or self.turns[-1]["first_audio"] is not None:
                self.errors.append((lineno, "stray_tool"))
            else:
                turn = self.turns[-1]
                if phase == "start":
                    if name in self.open_tools:
                        self.errors.append((lineno, "bad_tool"))
                    else:
                        self.open_tools[name] = t
                        turn["tools"].append(name)
                else:
                    if name not in self.open_tools:
                        self.errors.append((lineno, "bad_tool"))
                    else:
                        turn["tool_time"] += t - self.open_tools.pop(name)
        self._fire_timers(t, final_now=final_now)


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict:
    r = _Replayer({
        "min_silence": min_silence,
        "slow_silence": slow_silence,
        "max_wait": max_wait,
        "interrupt_min": interrupt_min,
    })
    for i, raw in enumerate(lines, start=1):
        r.line(i, raw)
    errors = sorted(r.errors, key=lambda e: e[0])
    return {"turns": r.turns, "interrupts": r.interrupts, "errors": errors, "end": r.end}


def _pct(vals, k):
    pos = math.ceil(k / 100 * len(vals))
    pos = min(max(pos, 1), len(vals))
    return vals[pos - 1]


def report(result: dict) -> str:
    turns = result["turns"]
    interrupts = result["interrupts"]
    errors = result["errors"]
    out = ["TURN REPORT",
           f"turns: {len(turns)}  interrupts: {len(interrupts)}  errors: {len(errors)}",
           " #  reply_at  latency  tools  int  text"]
    for tr in turns:
        lat = tr["latency"]
        latency_field = "-" if lat is None else f"{lat:.3f}"
        int_field = "yes" if tr["interrupted"] else "no "
        text = tr["text"]
        text_field = text[:27] + "..." if len(text) > 30 else text
        out.append(f"{tr['n']:>2}  {tr['reply_at']:>8.3f}  {latency_field:>7}  "
                   f"{tr['tool_time']:>5.3f}  {int_field}  {text_field}")
    lats = sorted(tr["latency"] for tr in turns if tr["latency"] is not None)
    if lats:
        out.append(f"latency p50: {_pct(lats, 50):.3f}  p90: {_pct(lats, 90):.3f}  max: {lats[-1]:.3f}")
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append(f"  line {ln}: {code}")
    else:
        out.append("errors: none")
    return "".join(line + "\n" for line in out)
