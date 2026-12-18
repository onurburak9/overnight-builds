"""Replay a voice agent's JSON Lines event log: user turns, barge-ins, latency report."""

import json
import math

EVENT_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
CONFIG_KEYS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
BACKCHANNEL = frozenset(["yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"])


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_finite_number(v):
    return _is_number(v) and math.isfinite(v)


def _words(text):
    out = []
    for piece in text.split():
        w = piece.lower().strip(",.?!")
        if w:
            out.append(w)
    return out


def _content_count(text):
    return sum(1 for w in _words(text) if w not in BACKCHANNEL)


def _fields_ok(obj):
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
    return True  # config, end


class _Replayer:
    def __init__(self, cfg):
        self.cfg = cfg
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None
        self.ended = False
        self.accepted = 0
        self.last_t = None
        # user side
        self.vad_on = False
        self.vad_off = 0
        self.vad_on_time = None
        self.buffer = []
        self.partial = None
        self.reply_now_at = None  # R4: a final forces the reply at this time
        # agent side
        self.playing = False
        self.playback_start = None
        self.playback_turn = None
        self.playback_interrupted = False
        self.open_tools = {}

    # ---- timers -------------------------------------------------------
    def _reply_due(self):
        if self.vad_on:
            return None
        if self.buffer:
            last = self.buffer[-1]
            if last.endswith((".", "?", "!")):
                silence = self.cfg["min_silence"]
            else:
                silence = self.cfg["slow_silence"]
            return self.vad_off + silence
        if self.partial is not None and _words(self.partial):
            return self.vad_off + self.cfg["max_wait"]
        return None

    def _interrupt_due(self):
        if self.playing and not self.playback_interrupted and self.vad_on:
            return max(self.vad_on_time, self.playback_start) + self.cfg["interrupt_min"]
        return None

    def _fire_timers(self, t):
        while True:
            r = self._reply_due()
            r_at = r
            if r is not None and self.reply_now_at is not None and r <= t:
                r_at = self.reply_now_at
            i = self._interrupt_due()
            r_ok = r_at is not None and r_at <= t
            i_ok = i is not None and i <= t
            if not r_ok and not i_ok:
                break
            if i_ok and (not r_ok or i <= r_at):
                self._fire_interrupt(i)
            else:
                self._fire_reply(r_at)
        self.reply_now_at = None

    def _fire_interrupt(self, at):
        self.playback_interrupted = True
        n = self.playback_turn
        self.interrupts.append({"at": at, "turn": n})
        if n is not None:
            self.turns[n - 1]["interrupted"] = True

    def _fire_reply(self, at):
        if self.buffer:
            text = " ".join(self.buffer)
        else:
            text = self.partial.strip()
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
        self.buffer = []
        self.partial = None
        self.open_tools = {}

    # ---- lines --------------------------------------------------------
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
        if not ("t" in obj and _is_finite_number(t) and t >= 0):
            self.errors.append((lineno, "bad_t"))
            return
        typ = obj.get("type")
        if not (isinstance(typ, str) and typ in EVENT_TYPES):
            self.errors.append((lineno, "bad_type"))
            return
        if not _fields_ok(obj):
            self.errors.append((lineno, "bad_field"))
            return
        if self.ended:
            self.errors.append((lineno, "after_end"))
            return
        if self.last_t is not None and t < self.last_t:
            self.errors.append((lineno, "out_of_order"))
            return
        if typ == "config":
            if self.accepted != 0:
                self.errors.append((lineno, "bad_config"))
                return
            for k, v in obj.items():
                if k in ("t", "type"):
                    continue
                if k not in CONFIG_KEYS or not (_is_finite_number(v) and v > 0):
                    self.errors.append((lineno, "bad_config"))
                    return
        # accepted event
        self.accepted += 1
        self.last_t = t
        self._fire_timers(t)
        self._handle(lineno, obj, typ, t)
        self._fire_timers(t)

    def _handle(self, lineno, obj, typ, t):
        if typ == "config":
            for k in CONFIG_KEYS:
                if k in obj:
                    self.cfg[k] = obj[k]
        elif typ == "end":
            self.end = t
            self.ended = True
        elif typ == "vad":
            sp = obj["speaking"]
            if sp == self.vad_on:
                return
            self.vad_on = sp
            if sp:
                self.vad_on_time = t
            else:
                self.vad_off = t
        elif typ == "stt":
            text = obj["text"]
            final = obj["final"]
            if self.playing and not self.playback_interrupted:
                if _content_count(text) >= 2:
                    self._fire_interrupt(t)
                else:
                    return  # B3
            if final:
                st = text.strip()
                if st:
                    self.buffer.append(st)
                self.partial = None
                if not self.vad_on:
                    due = self._reply_due()
                    if due is not None and due <= t:
                        self.reply_now_at = t
            else:
                self.partial = text
        elif typ == "agent_audio":
            pl = obj["playing"]
            if pl == self.playing:
                return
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
                        for start in self.open_tools.values():
                            turn["tool_time"] += t - start
                        self.open_tools = {}
                        self.playback_turn = turn["n"]
            else:
                self.playback_start = None
                self.playback_turn = None
                self.playback_interrupted = False
        elif typ == "tool":
            if not self.turns or self.turns[-1]["first_audio"] is not None:
                self.errors.append((lineno, "stray_tool"))
                return
            turn = self.turns[-1]
            name = obj["name"]
            if obj["phase"] == "start":
                if name in self.open_tools:
                    self.errors.append((lineno, "bad_tool"))
                    return
                self.open_tools[name] = t
                turn["tools"].append(name)
            else:
                if name not in self.open_tools:
                    self.errors.append((lineno, "bad_tool"))
                    return
                turn["tool_time"] += t - self.open_tools.pop(name)


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    cfg = {
        "min_silence": min_silence,
        "slow_silence": slow_silence,
        "max_wait": max_wait,
        "interrupt_min": interrupt_min,
    }
    r = _Replayer(cfg)
    for i, raw in enumerate(lines, start=1):
        r.line(i, raw)
    errors = sorted(r.errors, key=lambda e: e[0])
    return {"turns": r.turns, "interrupts": r.interrupts, "errors": errors, "end": r.end}


def _pct(values, k):
    pos = -(-k * len(values) // 100)  # exact ceil(k/100*count)
    pos = max(1, min(pos, len(values)))
    return values[pos - 1]


def report(result):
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
        out.append(f"latency p50: {_pct(lats, 50):.3f}  p90: {_pct(lats, 90):.3f}  "
                   f"max: {lats[-1]:.3f}")
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append(f"  line {ln}: {code}")
    else:
        out.append("errors: none")
    return "".join(line + "\n" for line in out)
