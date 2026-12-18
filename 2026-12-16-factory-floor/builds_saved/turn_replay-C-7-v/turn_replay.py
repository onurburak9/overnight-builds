"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

Standard library only.  See SPEC.md for the brief; decisions taken where the
brief is silent are documented in the docstrings below.
"""

import json
import math

__all__ = ["replay", "report"]

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
BACKCHANNEL = {
    "yeah", "yes", "yep", "yup", "ya", "ok", "okay", "k", "uh", "huh",
    "uh-huh", "uhhuh", "mhm", "mm", "mmm", "hmm", "hm", "right", "sure",
    "alright", "gotcha", "cool", "oh", "ah", "aha",
}
BACKCHANNEL_PHRASES = ("got it", "all right", "uh huh", "i see")
_EPS = 1e-9


def _num(x):
    """True for a finite int/float that is not a bool."""
    return (isinstance(x, (int, float)) and not isinstance(x, bool)
            and math.isfinite(x))


def _r(x):
    return None if x is None else round(x, 6)


def _is_backchannel(text):
    words = []
    for w in text.lower().split():
        w = w.strip(".,!?;:\"'()[]…-")
        if w:
            words.append(w)
    joined = " %s " % " ".join(words)
    for ph in BACKCHANNEL_PHRASES:
        joined = joined.replace(" %s " % ph, " ")
    return all(w in BACKCHANNEL for w in joined.split())


class _Turn:
    def __init__(self):
        self.n = None
        self.finals = []
        self.partial = None
        self.last_kind = None      # "final" | "partial" | None
        self.user_end = None
        self.reply_at = None
        self.first_audio = None
        self.tools = []
        self.tool_time = 0.0
        self.interrupted = False

    @property
    def has_text(self):
        return bool(self.finals) or self.partial is not None

    @property
    def text(self):
        if self.finals:
            return " ".join(self.finals)
        return self.partial or ""

    def as_dict(self):
        lat = None
        if self.first_audio is not None and self.user_end is not None:
            lat = _r(self.first_audio - self.user_end)
        return {
            "n": self.n,
            "text": self.text,
            "reply_at": _r(self.reply_at),
            "user_end": _r(self.user_end),
            "first_audio": _r(self.first_audio),
            "latency": lat,
            "tools": list(self.tools),
            "tool_time": _r(self.tool_time),
            "interrupted": self.interrupted,
        }


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0,
           interrupt_min=0.3):
    """Replay the log and return turns, interrupts, errors and end time.

    Line numbers are 1-based and count every line (blank and comment lines
    included).  A bad line is recorded once, with the first matching code in
    this order: bad_json, bad_t, bad_type, after_end, out_of_order, then the
    type-specific code (bad_field / bad_config / bad_tool / stray_tool); the
    line is otherwise ignored.

    Decisions where the brief is silent:
    * Silence rule: if the turn has any final transcript, its last final
      decides (min_silence if it ends in . ? !, else slow_silence); max_wait
      applies only when the turn has nothing but a partial.  The reply can
      never be decided before the transcript that decided it arrived.
    * Overlap: the user and the agent audio both active.  One interrupt at
      most per user turn: it fires when one overlap stretch lasts
      interrupt_min (``at`` = that stretch's start), or when the turn's text
      (final, or the partial if the turn ends with only a partial) is not a
      backchannel (``at`` = start of the turn's first overlap).  ``turn`` is
      the turn whose reply audio was playing (the most recently replied turn
      that had started audio), or None for audio no turn asked for.
    * Tools: a tool that starts after the user finished a turn and before
      its reply is decided belongs to that turn; otherwise to the most
      recently replied turn (or the open turn if none was replied yet).
      Tools that start before any turn belong to no turn.
    * ``lines`` may also be a single string (split into lines) or None.
    """
    if lines is None:
        lines = []
    elif isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    cfg = {"min_silence": min_silence, "slow_silence": slow_silence,
           "max_wait": max_wait, "interrupt_min": interrupt_min}
    errors = []
    turns = []                 # numbered turns, in order
    st = {
        "open": None,          # turn the user is currently building
        "deadline": None,      # pending reply decision time
        "speaking": False,
        "playing": False,
        "audio_turn": None,    # turn the agent audio currently belongs to
        "replied": None,       # most recently replied turn
        "await_audio": None,   # replied turn still waiting for first audio
        "ep": None,            # overlap episode (user talking over agent)
        "tools_open": {},      # name -> (start, turn or None)
    }
    interrupts = []
    end_t = None
    last_t = None

    def deadline_for(turn):
        if turn.finals:
            last = turn.finals[-1]
            silence = (cfg["min_silence"] if last.rstrip()[-1:] in ".?!"
                       else cfg["slow_silence"])
        else:
            silence = cfg["max_wait"]
        return round(turn.user_end + silence, 9)

    def fire(t):
        """Fire a pending reply decision if it is due at time t."""
        dl = st["deadline"]
        if dl is None or dl > t + _EPS:
            return
        turn = st["open"]
        st["deadline"] = None
        st["open"] = None
        settle(turn)
        ep = st["ep"]
        if ep is not None and ep["turn_obj"] is turn and not ep["active"]:
            st["ep"] = None
        if turn is None or not turn.has_text:
            return                     # noise with no transcript: no turn
        turn.reply_at = dl
        st["replied"] = turn
        st["await_audio"] = turn

    def interrupt(ep, at):
        if ep["fired"]:
            return
        ep["fired"] = True
        target = ep["target"]
        if target is not None:
            target.interrupted = True
        interrupts.append({"at": _r(at),
                           "turn": target.n if target is not None else None})

    def settle(turn):
        """Turn is being closed: real speech in its final text interrupts."""
        ep = st["ep"]
        if (turn is not None and ep is not None and ep["turn_obj"] is turn
                and turn.has_text and not _is_backchannel(turn.text)):
            interrupt(ep, ep["start"])

    def open_overlap(t):
        """User and agent audio are now both active."""
        ep = st["ep"]
        if ep is not None and ep["active"]:
            return
        if ep is None or ep["turn_obj"] is not st["open"]:
            ep = {"start": t, "target": st["audio_turn"],
                  "turn_obj": st["open"], "fired": False}
            st["ep"] = ep
        ep["active"] = True
        ep["seg"] = t

    def close_overlap(t):
        ep = st["ep"]
        if ep is None or not ep["active"]:
            return
        ep["active"] = False
        if t - ep["seg"] >= cfg["interrupt_min"] - _EPS:
            interrupt(ep, ep["seg"])
        if ep["turn_obj"] is not st["open"]:
            st["ep"] = None

    def ensure_numbered(turn):
        if turn.n is None:
            turn.n = len(turns) + 1
            turns.append(turn)

    for idx, raw in enumerate(lines, 1):
        if not isinstance(raw, str):
            errors.append((idx, "bad_json"))
            continue
        s = raw.strip()
        if not s or s.startswith("#"):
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
        if not _num(t) or t < 0:
            errors.append((idx, "bad_t"))
            continue
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in TYPES:
            errors.append((idx, "bad_type"))
            continue
        if end_t is not None:
            errors.append((idx, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((idx, "out_of_order"))
            continue

        # type-specific validation (before touching any state)
        if typ == "vad":
            if not isinstance(ev.get("speaking"), bool):
                errors.append((idx, "bad_field"))
                continue
        elif typ == "stt":
            if (not isinstance(ev.get("text"), str)
                    or not isinstance(ev.get("final"), bool)):
                errors.append((idx, "bad_field"))
                continue
        elif typ == "agent_audio":
            if not isinstance(ev.get("playing"), bool):
                errors.append((idx, "bad_field"))
                continue
        elif typ == "tool":
            name, phase = ev.get("name"), ev.get("phase")
            if (not isinstance(name, str) or not name.strip()
                    or phase not in ("start", "end")):
                errors.append((idx, "bad_tool"))
                continue
            if (phase == "end") != (name in st["tools_open"]):
                errors.append((idx, "stray_tool"))
                continue
        elif typ == "config":
            new = {}
            ok = True
            for k, v in ev.items():
                if k in ("t", "type"):
                    continue
                if k not in SETTINGS or not _num(v) or v <= 0:
                    ok = False
                    break
                new[k] = float(v)
            if not ok:
                errors.append((idx, "bad_config"))
                continue

        last_t = t
        fire(t)

        if typ == "vad":
            sp = ev["speaking"]
            if sp and not st["speaking"]:
                st["speaking"] = True
                if st["open"] is None:
                    st["open"] = _Turn()
                st["deadline"] = None          # user resumed: cancel decision
                st["open"].user_end = None
                if st["playing"]:
                    open_overlap(t)
            elif not sp and st["speaking"]:
                st["speaking"] = False
                close_overlap(t)
                turn = st["open"]
                turn.user_end = t
                st["deadline"] = deadline_for(turn)
        elif typ == "stt":
            turn = st["open"]
            text = ev["text"].strip()
            if turn is None or not text:
                continue                       # nothing to attach it to
            if ev["final"]:
                turn.finals.append(text)
                turn.partial = None
                turn.last_kind = "final"
            else:
                turn.partial = text
                turn.last_kind = "partial"
            ensure_numbered(turn)
            if not st["speaking"] and turn.user_end is not None:
                # cannot decide before this transcript was known
                st["deadline"] = max(t, deadline_for(turn))
            ep = st["ep"]
            if (ev["final"] and ep is not None and ep["turn_obj"] is turn
                    and not _is_backchannel(text)):
                interrupt(ep, ep["start"])
        elif typ == "agent_audio":
            if ev["playing"] and not st["playing"]:
                st["playing"] = True
                aw = st["await_audio"]
                if aw is not None:
                    aw.first_audio = t
                    st["await_audio"] = None
                    st["audio_turn"] = aw
                if st["speaking"]:
                    open_overlap(t)
            elif not ev["playing"] and st["playing"]:
                st["playing"] = False
                close_overlap(t)
        elif typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                op = st["open"]
                if (op is not None and op.user_end is not None
                        and op.has_text):
                    target = op        # agent is working on this turn
                else:
                    target = st["replied"] or op
                st["tools_open"][name] = (t, target)
                if target is not None:
                    target.tools.append(name)
            else:
                start, target = st["tools_open"].pop(name)
                if target is not None:
                    target.tool_time += t - start
        elif typ == "config":
            cfg.update(new)
        elif typ == "end":
            end_t = t

    # finalise at the end time (or the last good event time)
    stop = end_t if end_t is not None else last_t
    if stop is not None:
        fire(stop)
        close_overlap(stop)
        settle(st["open"])
        for name, (start, target) in st["tools_open"].items():
            if target is not None:
                target.tool_time += stop - start

    return {
        "turns": [tr.as_dict() for tr in turns if tr.has_text],
        "interrupts": sorted(interrupts, key=lambda i: i["at"]),
        "errors": errors,
        "end": end_t,
    }


def _fmt(x):
    return "-" if x is None else "%.3f" % x


def _pct(vals, q):
    k = max(1, math.ceil(q * len(vals)))
    return vals[k - 1]


def report(result):
    """Render a replay() result as the plain-text TURN REPORT."""
    turns = result.get("turns", [])
    interrupts = result.get("interrupts", [])
    errors = result.get("errors", [])
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d"
           % (len(turns), len(interrupts), len(errors)),
           " #  reply_at  latency  tools  int  text"]
    for tr in turns:
        row = "%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n"), _fmt(tr.get("reply_at")), _fmt(tr.get("latency")),
            _fmt(tr.get("tool_time")),
            "yes" if tr.get("interrupted") else "no",
            " ".join(str(tr.get("text", "")).split()))
        out.append(row.rstrip())
    lats = sorted(tr["latency"] for tr in turns
                  if tr.get("latency") is not None)
    if lats:
        out.append("latency p50: %s  p90: %s  max: %s"
                   % (_fmt(_pct(lats, 0.5)), _fmt(_pct(lats, 0.9)),
                      _fmt(lats[-1])))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
