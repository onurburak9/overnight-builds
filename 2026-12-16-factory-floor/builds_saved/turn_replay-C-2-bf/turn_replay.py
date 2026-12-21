"""turn_replay: replay a voice agent event log and report per-turn latency (see SPEC.md)."""
import json, math
from decimal import Decimal
from fractions import Fraction

BACKCHANNEL = {"yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"}
TYPES = {"vad", "stt", "agent_audio", "tool", "config", "end"}
PARAMS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")


def words(text):
    out = []
    for w in text.split():
        w = w.lower().strip(",.?!")
        if w:
            out.append(w)
    return out


def content_words(text):
    return [w for w in words(text) if w not in BACKCHANNEL]


def is_num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:  # huge ints are finite
        return True


def exact(x):
    """Exact rational value of a log number: floats by their shortest decimal repr, so
    0.1 + 0.2 == 0.3 and huge ints never overflow (review findings 1-3)."""
    return Fraction(x) if isinstance(x, int) else Fraction(repr(x))


def to_float(fr):
    try:
        return float(fr)
    except OverflowError:
        return math.inf if fr > 0 else -math.inf


def field_ok(ev):
    ty = ev["type"]
    if ty == "vad":
        return isinstance(ev.get("speaking"), bool)
    if ty == "stt":
        return isinstance(ev.get("text"), str) and isinstance(ev.get("final"), bool)
    if ty == "agent_audio":
        return isinstance(ev.get("playing"), bool)
    if ty == "tool":
        n = ev.get("name")
        return isinstance(n, str) and n != "" and ev.get("phase") in ("start", "end")
    return True


class _State:
    def __init__(self, params):
        self.p = {k: exact(v) for k, v in params.items()}
        self.speaking = False
        self.vad_on = None
        self.vad_off = Fraction(0)
        self.vad_off_raw = 0.0
        self.playing = False
        self.play_start = None
        self.play_turn = None
        self.interrupted = False
        self.finals = []
        self.partial = None
        self.turns = []
        self.interrupts = []
        self.open_tools = {}
        self.tx = []  # per turn: exact (user_end, tool_time)

    # timers
    def reply_due(self):
        if self.speaking:
            return None
        if self.finals:
            sil = self.p["min_silence"] if self.finals[-1].endswith((".", "?", "!")) else self.p["slow_silence"]
            return self.vad_off + sil
        if self.partial is not None and words(self.partial):
            return self.vad_off + self.p["max_wait"]
        return None

    def int_due(self):
        if self.playing and not self.interrupted and self.speaking:
            return max(self.vad_on, self.play_start) + self.p["interrupt_min"]
        return None

    def fire(self, t):
        while True:
            i, r = self.int_due(), self.reply_due()
            c = [(x, k) for x, k in ((i, 0), (r, 1)) if x is not None and x <= t]
            if not c:
                return
            at, k = min(c)
            if k == 0:
                self.do_interrupt(to_float(at))
            else:
                self.do_reply(to_float(at))

    def do_interrupt(self, at):
        self.interrupted = True
        self.interrupts.append({"at": at, "turn": self.play_turn})
        if self.play_turn is not None:
            self.turns[self.play_turn - 1]["interrupted"] = True

    def do_reply(self, at):
        text = " ".join(self.finals) if self.finals else self.partial.strip()
        self.turns.append({"n": len(self.turns) + 1, "text": text, "reply_at": at,
                           "user_end": self.vad_off_raw, "first_audio": None, "latency": None,
                           "tools": [], "tool_time": 0.0, "interrupted": False})
        self.tx.append([self.vad_off, Fraction(0)])
        self.finals, self.partial = [], None
        self.open_tools = {}

    def add_tool_time(self, n, dt):
        x = self.tx[n - 1]
        x[1] += dt
        self.turns[n - 1]["tool_time"] = to_float(x[1])

    # events (return an error code or None)
    def handle(self, ev, t):
        raw, ty = ev["t"], ev["type"]
        if ty == "vad":
            s = ev["speaking"]
            if s != self.speaking:
                self.speaking = s
                if s:
                    self.vad_on = t
                else:
                    self.vad_off, self.vad_off_raw = t, raw
        elif ty == "agent_audio":
            pl = ev["playing"]
            if pl != self.playing:
                self.playing = pl
                if pl:
                    self.play_start = t
                    self.interrupted = False
                    self.play_turn = None
                    if self.turns and self.turns[-1]["first_audio"] is None:
                        tr = self.turns[-1]
                        tr["first_audio"] = raw
                        tr["latency"] = to_float(t - self.tx[tr["n"] - 1][0])
                        for st in self.open_tools.values():
                            self.add_tool_time(tr["n"], t - st)
                        self.open_tools = {}
                        self.play_turn = tr["n"]
        elif ty == "stt":
            text = ev["text"]
            if self.playing and not self.interrupted:
                if len(content_words(text)) >= 2:
                    self.do_interrupt(raw)
                else:
                    return None
            if ev["final"]:
                s = text.strip()
                if s:
                    self.finals.append(s)
                self.partial = None
                due = self.reply_due()
                if self.finals and due is not None and due <= t:
                    self.do_reply(raw)
            else:
                self.partial = text
        elif ty == "tool":
            if not self.turns or self.turns[-1]["first_audio"] is not None:
                return "stray_tool"
            tr, name = self.turns[-1], ev["name"]
            if ev["phase"] == "start":
                if name in self.open_tools:
                    return "bad_tool"
                self.open_tools[name] = t
                tr["tools"].append(name)
            else:
                if name not in self.open_tools:
                    return "bad_tool"
                self.add_tool_time(tr["n"], t - self.open_tools.pop(name))
        return None


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    st = _State({"min_silence": min_silence, "slow_silence": slow_silence,
                 "max_wait": max_wait, "interrupt_min": interrupt_min})
    errors, last_t, ended, end_t, accepted = [], None, False, None, 0
    for i, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            errors.append((i, "bad_json")); continue
        if not isinstance(ev, dict):
            errors.append((i, "bad_json")); continue
        t = ev.get("t")
        if not is_num(t) or t < 0:
            errors.append((i, "bad_t")); continue
        ty = ev.get("type")
        if not isinstance(ty, str) or ty not in TYPES:
            errors.append((i, "bad_type")); continue
        if not field_ok(ev):
            errors.append((i, "bad_field")); continue
        if ended:
            errors.append((i, "after_end")); continue
        t = exact(t)
        if last_t is not None and t < last_t:
            errors.append((i, "out_of_order")); continue
        if ev["type"] == "config":
            extra = set(ev) - {"t", "type"}
            if accepted or not extra <= set(PARAMS) or not all(is_num(ev[k]) and ev[k] > 0 for k in extra):
                errors.append((i, "bad_config")); continue
        accepted += 1
        last_t = t
        st.fire(t)
        if ev["type"] == "config":
            for k in set(ev) - {"t", "type"}:
                st.p[k] = exact(ev[k])
        elif ev["type"] == "end":
            ended, end_t = True, ev["t"]
        else:
            err = st.handle(ev, t)
            if err:
                errors.append((i, err))
        st.fire(t)
    return {"turns": st.turns, "interrupts": st.interrupts, "errors": errors, "end": end_t}


def _f3(x):
    try:
        return format(x, ".3f")
    except OverflowError:  # huge int times (review finding 2)
        return format(Decimal(x), ".3f")


def report(result):
    turns = result["turns"]
    out = ["TURN REPORT",
           f"turns: {len(turns)}  interrupts: {len(result['interrupts'])}  errors: {len(result['errors'])}",
           " #  reply_at  latency  tools  int  text"]
    for tr in turns:
        lat = "-" if tr["latency"] is None else _f3(tr["latency"])
        txt = tr["text"] if len(tr["text"]) <= 30 else tr["text"][:27] + "..."
        it = "yes" if tr["interrupted"] else "no "
        out.append(f"{tr['n']:>2}  {_f3(tr['reply_at']):>8}  {lat:>7}  {_f3(tr['tool_time']):>5}  {it}  {txt}")
    lats = sorted(tr["latency"] for tr in turns if tr["latency"] is not None)
    if lats:
        def pk(k):
            pos = max(1, -(-k * len(lats) // 100))
            return lats[min(pos, len(lats)) - 1]
        out.append(f"latency p50: {_f3(pk(50))}  p90: {_f3(pk(90))}  max: {_f3(lats[-1])}")
    else:
        out.append("latency p50: -  p90: -  max: -")
    if result["errors"]:
        out.append("errors:")
        out += [f"  line {n}: {c}" for n, c in result["errors"]]
    else:
        out.append("errors: none")
    return "\n".join(out) + "\n"
