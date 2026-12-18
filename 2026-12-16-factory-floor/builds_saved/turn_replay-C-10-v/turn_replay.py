"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

Standard library only.  See SPEC.md for the brief.  Decisions taken where the
brief is silent are documented inline (search for "Decision").
"""

import json
import math
import re

__all__ = ["replay", "report"]

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
EVENT_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
FINISHED_PUNCT = (".", "?", "!")

# Decision: short acknowledgements that do not count as "something real".
# Single words are checked token by token; the multi-word phrases are only
# backchannel as a whole ("got it", "i see"), so "I see it" is real speech.
BACKCHANNEL = frozenset({
    "yeah", "yea", "yep", "yes", "yup", "ok", "okay", "k", "uh", "huh",
    "uh-huh", "uhhuh", "mhm", "mm", "mmm", "hmm", "hm", "um", "right",
    "sure", "ah", "oh", "aha", "ha", "cool", "alright", "gotcha",
})
BACKCHANNEL_PHRASES = ("got it", "i see")
# Unicode-aware words (any script); "_" is not a word character here.
_WORD = re.compile(r"[^\W_]+(?:['\u2019-][^\W_]+)*")


def _r(x):
    """Round away float noise from additions/subtractions."""
    return None if x is None else round(x, 9)


def _is_num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(float(v))
    except (OverflowError, ValueError):
        return False  # e.g. an int too large for a float


def _valid_setting(v):
    return _is_num(v) and v >= 0


def _is_real_speech(text):
    s = " " + " ".join(_WORD.findall(text.lower())) + " "
    for phrase in BACKCHANNEL_PHRASES:
        s = s.replace(" %s " % phrase, " ")
    return any(w not in BACKCHANNEL for w in s.split())


class _Pending:
    """A user turn that has started but not yet been replied to."""

    def __init__(self):
        self.speaking = False
        self.user_end = None
        self.finals = []          # list of (t, text)
        self.partial = None       # latest partial after the last final
        self.partial_t = None

    def has_transcript(self):
        return bool(self.finals) or self.partial is not None

    def text(self):
        parts = [txt.strip() for _, txt in self.finals if txt.strip()]
        if self.partial is not None and self.partial.strip():
            parts.append(self.partial.strip())
        return " ".join(parts)

    def deadline(self, cfg):
        """Time at which the agent would decide the user has finished, or None.

        The caller clamps this to the time the current state became known,
        so a decision is never dated before the event that enabled it.
        """
        if self.speaking or self.user_end is None:
            return None
        cap = self.user_end + cfg["max_wait"]
        if not self.has_transcript() or self.partial is not None:
            # Only a partial (or, Decision, no transcript at all yet) for the
            # latest speech: wait up to max_wait.
            return cap
        last_text = self.finals[-1][1]
        if last_text.rstrip().endswith(FINISHED_PUNCT):
            silence = cfg["min_silence"]
        else:
            silence = cfg["slow_silence"]
        return min(self.user_end + silence, cap)


class _Replayer:
    def __init__(self, cfg):
        self.cfg = cfg
        self.turns = []
        self.interrupts = []
        self.errors = []
        self.end = None
        self.last_t = None
        self.pending = None
        self.playing = False
        self.seen_vad = False        # the log carries VAD events
        self.late_base = None        # (n, finals text) of a turn replied on
                                     # a partial or on no transcript
        self.play_start = None       # t the current playback began
        self.play_turn = None        # turn dict the current playback belongs to
        self.play_interrupted = False
        self.barge_start = None      # t the current overlap began
        self.barge_at = None         # t the latest overlap in this playback began
        self.open_tools = {}         # name -> (start_t, turn dict)

    # ----- timers -------------------------------------------------------
    def _next_timer(self):
        """Return (time, kind) of the earliest pending timer, or None."""
        cands = []
        if self.pending is not None:
            d = self.pending.deadline(self.cfg)
            if d is not None:
                cands.append((d, 0, "reply"))
        if (self.barge_start is not None and self.playing
                and not self.play_interrupted and self.pending is not None
                and self.pending.speaking):
            cands.append((self.barge_start + self.cfg["interrupt_min"], 1,
                          "interrupt"))
        if not cands:
            return None
        d, _, kind = min(cands)
        # A timer computed from state known at last_t cannot fire before it
        # (late transcript, config change): fire at last_t instead.
        if self.last_t is not None and d < self.last_t:
            d = self.last_t
        return d, kind

    def _fire_until(self, t):
        """Fire every timer due at or before t (t=None: all of them)."""
        while True:
            nxt = self._next_timer()
            if nxt is None or (t is not None and nxt[0] > t):
                return
            when, kind = nxt
            if kind == "reply":
                self._reply(when)
            else:
                self._interrupt()

    def _reply(self, when):
        p = self.pending
        turn = {
            "n": len(self.turns) + 1,
            "text": p.text(),
            "reply_at": _r(when),
            "user_end": float(p.user_end),
            "first_audio": None,
            "latency": None,
            "tools": [],
            "tool_time": 0.0,
            "interrupted": False,
        }
        self.turns.append(turn)
        if p.partial is not None or not turn["text"]:
            self.late_base = (turn["n"], " ".join(
                txt.strip() for _, txt in p.finals if txt.strip()))
        else:
            self.late_base = None
        self.pending = None
        self.barge_start = None

    def _interrupt(self):
        if self.play_interrupted or self.barge_at is None:
            return
        self.play_interrupted = True
        turn = self.play_turn
        if turn is not None:
            turn["interrupted"] = True
        self.interrupts.append({"at": _r(self.barge_at),
                                "turn": turn["n"] if turn else None})

    # ----- event handlers -----------------------------------------------
    def _pending(self):
        if self.pending is None:
            self.pending = _Pending()
        return self.pending

    def on_vad(self, t, ev):
        speaking = ev["speaking"]
        self.seen_vad = True
        if speaking:
            p = self._pending()
            if p.speaking:
                return
            p.speaking = True
            if self.playing and not self.play_interrupted:
                self.barge_start = t
                self.barge_at = t
        else:
            p = self.pending
            if p is None or not p.speaking:
                return  # Decision: redundant "stopped" is a no-op.
            p.speaking = False
            p.user_end = t
            self.barge_start = None

    def on_stt(self, t, ev):
        text, final = ev["text"], ev["final"]
        if self.pending is None and self.seen_vad and self.turns:
            # Decision: no VAD start since the last reply, in a log that has
            # VAD, so this is a late transcript of the already replied turn,
            # not new speech.  A final replaces the partial the turn was
            # replied on (or extends its finals); a partial only updates a
            # turn whose text still ends in a partial or is empty.
            turn = self.turns[-1]
            txt = text.strip()
            if not txt:
                return
            lb = self.late_base
            if lb is not None and lb[0] == turn["n"]:
                turn["text"] = (lb[1] + " " + txt).strip()
                if final:
                    self.late_base = None
            elif final:
                turn["text"] = (turn["text"] + " " + txt).strip()
            return
        p = self._pending()
        if final:
            p.finals.append((t, text))
            p.partial = None
            p.partial_t = None
        else:
            p.partial = text
            p.partial_t = t
        if not p.speaking and p.user_end is None:
            # Decision: transcript with no preceding VAD - user is silent now.
            p.user_end = t
        # Saying something real over the agent is an interrupt, even when
        # the transcript lands after the user stopped talking, as long as
        # the speech it belongs to overlapped this playback.
        if (self.playing and not self.play_interrupted
                and _is_real_speech(text)):
            overlapped = (self.barge_at is not None or p.speaking
                          or p.user_end >= self.play_start)
            if overlapped:
                if self.barge_at is None:
                    self.barge_at = max(p.user_end, self.play_start)
                self._interrupt()

    def on_audio(self, t, ev):
        playing = ev["playing"]
        if playing:
            if self.playing:
                return
            self.playing = True
            self.play_start = t
            self.play_interrupted = False
            self.barge_start = None
            self.barge_at = None
            if self.pending is not None and self.pending.speaking:
                # User already talking when the audio starts: time the
                # overlap from the audio start.
                self.barge_start = t
                self.barge_at = t
            turn = self.turns[-1] if self.turns else None
            self.play_turn = turn
            if turn is not None and turn["first_audio"] is None:
                turn["first_audio"] = float(t)
                turn["latency"] = _r(t - turn["user_end"])
        else:
            if not self.playing:
                return
            self.playing = False
            self.play_start = None
            self.play_turn = None
            self.barge_start = None
            self.barge_at = None

    def on_tool(self, t, ev, lineno):
        name, phase = ev["name"], ev["phase"]
        if phase == "start":
            if name in self.open_tools:
                self.errors.append((lineno, "bad_tool"))
                return
            if not self.turns:
                self.errors.append((lineno, "stray_tool"))
                return
            turn = self.turns[-1]
            turn["tools"].append(name)
            self.open_tools[name] = (t, turn)
        else:
            if name not in self.open_tools:
                self.errors.append((lineno, "stray_tool"))
                return
            self._close_tool(name, t)

    def _close_tool(self, name, t):
        start, turn = self.open_tools.pop(name)
        turn["tool_time"] = _r(turn["tool_time"] + (t - start))

    def on_config(self, ev, lineno):
        new = {}
        for k, v in ev.items():
            if k in ("t", "type"):
                continue
            if k not in SETTINGS or not _valid_setting(v):
                self.errors.append((lineno, "bad_config"))
                return
            new[k] = float(v)
        if not new:
            self.errors.append((lineno, "bad_config"))
            return
        self.cfg.update(new)

    # ----- main loop ------------------------------------------------------
    def feed(self, lineno, line):
        if not isinstance(line, str):
            if isinstance(line, (bytes, bytearray)):
                try:
                    line = line.decode("utf-8")
                except UnicodeDecodeError:
                    self.errors.append((lineno, "bad_json"))
                    return
            else:
                self.errors.append((lineno, "bad_json"))
                return
        s = line.strip()
        if not s or s.startswith("#"):
            return
        try:
            ev = json.loads(s)
        except (ValueError, RecursionError):
            self.errors.append((lineno, "bad_json"))
            return
        if not isinstance(ev, dict):
            self.errors.append((lineno, "bad_json"))
            return
        t = ev.get("t")
        if not _is_num(t) or t < 0:
            self.errors.append((lineno, "bad_t"))
            return
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in EVENT_TYPES:
            self.errors.append((lineno, "bad_type"))
            return
        if self.end is not None:
            self.errors.append((lineno, "after_end"))
            return
        if self.last_t is not None and t < self.last_t:
            self.errors.append((lineno, "out_of_order"))
            return
        if not self._fields_ok(typ, ev):
            self.errors.append((lineno, "bad_field"))
            return
        if typ == "tool" and not self._tool_ok(ev):
            self.errors.append((lineno, "bad_tool"))
            return

        # Timers due at or before this event fire first (inclusive), using
        # the state known before it.
        self._fire_until(t)
        self.last_t = t

        if typ == "vad":
            self.on_vad(t, ev)
        elif typ == "stt":
            self.on_stt(t, ev)
        elif typ == "agent_audio":
            self.on_audio(t, ev)
        elif typ == "tool":
            self.on_tool(t, ev, lineno)
        elif typ == "config":
            self.on_config(ev, lineno)
        elif typ == "end":
            self.end = float(t)
            for name in list(self.open_tools):
                self._close_tool(name, t)

    @staticmethod
    def _fields_ok(typ, ev):
        if typ == "vad":
            return isinstance(ev.get("speaking"), bool)
        if typ == "stt":
            return (isinstance(ev.get("text"), str)
                    and isinstance(ev.get("final"), bool))
        if typ == "agent_audio":
            return isinstance(ev.get("playing"), bool)
        if typ == "tool":
            return (isinstance(ev.get("name"), str)
                    and isinstance(ev.get("phase"), str))
        return True

    @staticmethod
    def _tool_ok(ev):
        # Decision: fields present with the right type but unusable values
        # (empty name, unknown phase) are bad_tool, like a duplicate start.
        return ev["name"].strip() != "" and ev["phase"] in ("start", "end")

    def finish(self):
        if self.end is None:
            # Decision: a log that stops without "end" lets pending
            # decisions play out; open tools close at the last event.
            self._fire_until(None)
            for name in list(self.open_tools):
                self._close_tool(name, self.last_t)
        return {
            "turns": self.turns,
            "interrupts": self.interrupts,
            "errors": self.errors,
            "end": self.end,
        }


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0,
           interrupt_min=0.3):
    """Replay an event log (list of JSON Lines strings) into turns."""
    cfg = {"min_silence": min_silence, "slow_silence": slow_silence,
           "max_wait": max_wait, "interrupt_min": interrupt_min}
    for k, v in cfg.items():
        if not _valid_setting(v):
            raise ValueError("%s must be a finite number >= 0" % k)
        cfg[k] = float(v)
    r = _Replayer(cfg)
    if lines is None:
        lines = []
    elif isinstance(lines, (str, bytes)):
        lines = lines.splitlines()
    for i, line in enumerate(lines, start=1):
        try:
            r.feed(i, line)
        except Exception:  # never crash on a messy log
            r.errors.append((i, "bad_field"))
    return r.finish()


def _pct(sorted_vals, p):
    """Nearest-rank percentile."""
    k = max(1, math.ceil(p * len(sorted_vals)))
    return sorted_vals[k - 1]


def _f(x):
    return "-" if x is None else "%.3f" % x


def report(result):
    """Render the result of replay() as a fixed-layout text report."""
    turns = result.get("turns", []) or []
    interrupts = result.get("interrupts", []) or []
    errors = result.get("errors", []) or []
    out = [
        "TURN REPORT",
        "turns: %d  interrupts: %d  errors: %d"
        % (len(turns), len(interrupts), len(errors)),
        "%2s  %8s  %7s  %5s  %-3s  %s"
        % ("#", "reply_at", "latency", "tools", "int", "text"),
    ]
    for turn in turns:
        text = " ".join(str(turn.get("text", "")).split())
        row = "%2s  %8s  %7s  %5s  %-3s  %s" % (
            turn.get("n"), _f(turn.get("reply_at")), _f(turn.get("latency")),
            _f(turn.get("tool_time", 0.0)),
            "yes" if turn.get("interrupted") else "no", text)
        out.append(row.rstrip())
    lats = sorted(t["latency"] for t in turns if t.get("latency") is not None)
    if lats:
        out.append("latency p50: %s  p90: %s  max: %s"
                   % (_f(_pct(lats, 0.5)), _f(_pct(lats, 0.9)), _f(lats[-1])))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for lineno, code in errors:
            out.append("  line %s: %s" % (lineno, code))
    return "\n".join(out)
