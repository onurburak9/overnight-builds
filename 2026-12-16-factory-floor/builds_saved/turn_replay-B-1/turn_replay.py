"""turn_replay: replay a voice agent's JSON Lines event log (Spec T5).

Decides when user turns end, detects barge-ins, measures latency, and renders a
fixed-format text report. Python 3 standard library only.
"""
import json
import math
from fractions import Fraction

__all__ = ["replay", "report"]

EVENT_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
CONFIG_KEYS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
BACKCHANNELS = frozenset(("yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"))


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _is_finite_number(x):
    if not _is_number(x):
        return False
    if isinstance(x, int):
        return True  # ints are always finite (math.isfinite may overflow on huge ints)
    return math.isfinite(x)


def _exact(a, b, op):
    """a op b without raising: on overflow (huge int with float) or a non-finite float
    result, compute exactly with Fraction so time comparisons stay correct."""
    try:
        r = op(a, b)
    except OverflowError:
        return op(Fraction(a), Fraction(b))
    if isinstance(r, float) and not math.isfinite(r):
        return op(Fraction(a), Fraction(b))
    return r


def _add(a, b):
    return _exact(a, b, lambda x, y: x + y)


def _sub(a, b):
    return _exact(a, b, lambda x, y: x - y)


def _words(text):
    """W1: whitespace pieces, lowercased, `, . ? !` stripped from both ends, empties dropped."""
    out = []
    for piece in text.split():
        w = piece.lower().strip(",.?!")
        if w:
            out.append(w)
    return out


def _content_count(text):
    return sum(1 for w in _words(text) if w not in BACKCHANNELS)


class _Replayer:
    def __init__(self, params):
        self.params = params
        self.last_t = None
        self.accepted = 0
        self.ended = False
        # VAD
        self.vad_on = False
        self.vad_on_time = None
        self.vad_off = 0
        # user speech
        self.buffer = []
        self.partial = None
        # agent audio
        self.playing = False
        self.play_start = None
        self.play_turn = None
        self.play_interrupted = False
        # tools of the latest turn
        self.open_tools = {}
        # output
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None

    # ------------------------------------------------------------ validation

    def _check(self, raw):
        """Return (code, obj). code is None for a line to accept, "skip" for P1 skips."""
        if not isinstance(raw, str):
            return "bad_json", None
        s = raw.strip()
        if s == "" or s[0] == "#":
            return "skip", None
        # P2
        try:
            obj = json.loads(s)
        except Exception:  # ValueError, RecursionError, ...
            return "bad_json", None
        if not isinstance(obj, dict):
            return "bad_json", None
        # P3
        if "t" not in obj:
            return "bad_t", None
        t = obj["t"]
        if not _is_finite_number(t) or t < 0:
            return "bad_t", None
        typ = obj.get("type")
        if not isinstance(typ, str) or typ not in EVENT_TYPES:
            return "bad_type", None
        # P4
        if not self._fields_ok(typ, obj):
            return "bad_field", None
        # P6
        if self.ended:
            return "after_end", None
        # P5
        if self.last_t is not None and t < self.last_t:
            return "out_of_order", None
        # C1
        if typ == "config" and not self._config_ok(obj):
            return "bad_config", None
        return None, obj

    @staticmethod
    def _fields_ok(typ, obj):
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
        return True  # config (checked by C1), end

    def _config_ok(self, obj):
        if self.accepted > 0:
            return False
        for k, v in obj.items():
            if k in ("t", "type"):
                continue
            if k not in CONFIG_KEYS:
                return False
            if not _is_finite_number(v) or not v > 0:
                return False
        return True

    # ------------------------------------------------------------ timers

    def _reply_due(self):
        """Return (due, text) or None."""
        if self.vad_on:
            return None
        if self.buffer:
            last = self.buffer[-1]
            silence = (self.params["min_silence"] if last[-1] in ".?!"
                       else self.params["slow_silence"])
            return _add(self.vad_off, silence), " ".join(self.buffer)
        if self.partial is not None and _words(self.partial):
            return _add(self.vad_off, self.params["max_wait"]), self.partial.strip()
        return None

    def _interrupt_due(self):
        if self.playing and not self.play_interrupted and self.vad_on:
            return _add(max(self.vad_on_time, self.play_start), self.params["interrupt_min"])
        return None

    def _fire_timers(self, t):
        while True:
            ri = self._interrupt_due()
            rr = self._reply_due()
            i_ok = ri is not None and ri <= t
            r_ok = rr is not None and rr[0] <= t
            if not i_ok and not r_ok:
                return
            if i_ok and (not r_ok or ri <= rr[0]):
                self._fire_interrupt(ri)
            else:
                self._fire_reply(rr[0], rr[1])

    def _fire_interrupt(self, at):
        self.interrupts.append({"at": at, "turn": self.play_turn})
        self.play_interrupted = True
        if self.play_turn is not None:
            self.turns[self.play_turn - 1]["interrupted"] = True

    def _fire_reply(self, at, text):
        self.open_tools = {}
        self.turns.append({
            "n": len(self.turns) + 1,
            "text": text,
            "reply_at": at,
            "user_end": self.vad_off,
            "first_audio": None,
            "latency": None,
            "tools": [],
            "tool_time": 0.0,
            "interrupted": False,
        })
        self.buffer = []
        self.partial = None

    # ------------------------------------------------------------ events

    def feed(self, lineno, raw):
        code, obj = self._check(raw)
        if code == "skip":
            return
        if code is not None:
            self.errors.append((lineno, code))
            return
        t = obj["t"]
        self._fire_timers(t)
        getattr(self, "_on_" + obj["type"])(lineno, t, obj)
        self._fire_timers(t)
        self.last_t = t
        self.accepted += 1

    def _on_config(self, lineno, t, obj):
        for k in CONFIG_KEYS:
            if k in obj:
                self.params[k] = obj[k]

    def _on_end(self, lineno, t, obj):
        self.end = t
        self.ended = True

    def _on_vad(self, lineno, t, obj):
        speaking = obj["speaking"]
        if speaking == self.vad_on:
            return
        if speaking:
            self.vad_on = True
            self.vad_on_time = t
        else:
            self.vad_on = False
            self.vad_off = t

    def _on_stt(self, lineno, t, obj):
        text = obj["text"]
        if self.playing and not self.play_interrupted:
            if _content_count(text) >= 2:
                self._fire_interrupt(t)  # B2, then handled normally
            else:
                return  # B3
        if obj["final"]:
            self.partial = None
            s = text.strip()
            if s:
                self.buffer.append(s)
            if not self.vad_on:
                due = self._reply_due()
                if due is not None and due[0] <= t:
                    self._fire_reply(t, due[1])  # R4
        else:
            self.partial = text

    def _on_agent_audio(self, lineno, t, obj):
        playing = obj["playing"]
        if playing == self.playing:
            return
        if not playing:
            self.playing = False
            return
        self.playing = True
        self.play_start = t
        self.play_interrupted = False
        self.play_turn = None
        if self.turns:
            turn = self.turns[-1]
            if turn["first_audio"] is None and t >= turn["reply_at"]:
                turn["first_audio"] = t
                turn["latency"] = _sub(t, turn["user_end"])
                for start in self.open_tools.values():
                    turn["tool_time"] = _add(turn["tool_time"], _sub(t, start))
                self.open_tools = {}
                self.play_turn = turn["n"]

    def _on_tool(self, lineno, t, obj):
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
            turn["tool_time"] = _add(turn["tool_time"], _sub(t, self.open_tools.pop(name)))


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    params = {"min_silence": min_silence, "slow_silence": slow_silence,
              "max_wait": max_wait, "interrupt_min": interrupt_min}
    r = _Replayer(params)
    for i, raw in enumerate(lines, 1):
        r.feed(i, raw)
    errors = sorted(r.errors, key=lambda e: e[0])
    return {"turns": r.turns, "interrupts": r.interrupts, "errors": errors, "end": r.end}


def _nearest_rank(sorted_vals, k):
    count = len(sorted_vals)
    rank = -(-k * count // 100)  # integer ceil(k/100*count)
    rank = max(1, min(rank, count))
    return sorted_vals[rank - 1]


def _f3(x):
    """Format like f"{x:.3f}"; fall back to exact rounding when float conversion overflows."""
    try:
        return format(x, ".3f")
    except (OverflowError, TypeError, ValueError):
        q = round(Fraction(x) * 1000)  # half-even, exact
        sign = "-" if q < 0 else ""
        q = abs(q)
        return f"{sign}{q // 1000}.{q % 1000:03d}"


def report(result):
    turns = result["turns"]
    interrupts = result["interrupts"]
    errors = result["errors"]
    out = [
        "TURN REPORT",
        f"turns: {len(turns)}  interrupts: {len(interrupts)}  errors: {len(errors)}",
        " #  reply_at  latency  tools  int  text",
    ]
    for tr in turns:
        lat = tr["latency"]
        latency_field = "-" if lat is None else _f3(lat)
        int_field = "yes" if tr["interrupted"] else "no "
        text = tr["text"]
        text_field = text if len(text) <= 30 else text[:27] + "..."
        out.append(f"{tr['n']:>2}  {_f3(tr['reply_at']):>8}  {latency_field:>7}  "
                   f"{_f3(tr['tool_time']):>5}  {int_field}  {text_field}")
    lats = sorted(tr["latency"] for tr in turns if tr["latency"] is not None)
    if lats:
        out.append(f"latency p50: {_f3(_nearest_rank(lats, 50))}  "
                   f"p90: {_f3(_nearest_rank(lats, 90))}  max: {_f3(lats[-1])}")
    else:
        out.append("latency p50: -  p90: -  max: -")
    if not errors:
        out.append("errors: none")
    else:
        out.append("errors:")
        for e in errors:
            out.append(f"  line {e[0]}: {e[1]}")
    return "\n".join(out) + "\n"
