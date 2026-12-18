"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

For each user turn it reports when the agent decided the user had finished
(``reply_at``), when the user stopped speaking (``user_end``), when the agent's
audio first played (``first_audio``) and the latency between the two, plus
tool time and whether the agent's reply was interrupted.

Design decisions where the brief is silent are documented inline (``Decision:``).
Standard library only.
"""

import json
import math

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
EVENT_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
FINISHED_ENDINGS = (".", "?", "!")

# Decision: what counts as "just a backchannel" (not something real).
BACKCHANNELS = frozenset({
    "yeah", "yes", "yep", "yup", "ok", "okay", "k", "uh huh", "uh-huh", "mhm",
    "mm", "mmhm", "mm hmm", "hmm", "right", "sure", "alright", "all right",
    "got it", "i see", "cool", "nice", "uh", "um", "ah", "oh",
})

_EPS = 1e-9


def _num(x):
    """True for a finite real number (bool is not a number here)."""
    return (isinstance(x, (int, float)) and not isinstance(x, bool)
            and math.isfinite(x))


def _r(x):
    """Round away float noise; None passes through."""
    return None if x is None else round(x, 6)


def _is_backchannel(text):
    words = "".join(c if (c.isalnum() or c in " -'") else " "
                    for c in text.lower()).split()
    if not words:
        return True  # nothing said
    return " ".join(words) in BACKCHANNELS


class _Turn:
    def __init__(self):
        self.n = None            # assigned once the turn has any text
        self.finals = []         # final transcript segments
        self.partial = None      # latest partial after the last final
        self.reply_at = None
        self.user_end = None
        self.first_audio = None
        self.tools = []
        self.tool_time = 0.0
        self.interrupted = False
        self.deadline = None     # pending reply decision time

    @property
    def text(self):
        parts = list(self.finals)
        if self.partial:
            parts.append(self.partial)
        return " ".join(parts)

    def as_dict(self):
        latency = None
        if self.first_audio is not None and self.user_end is not None:
            latency = self.first_audio - self.user_end
        return {
            "n": self.n,
            "text": self.text,
            "reply_at": _r(self.reply_at),
            "user_end": _r(self.user_end),
            "first_audio": _r(self.first_audio),
            "latency": _r(latency),
            "tools": list(self.tools),
            "tool_time": _r(self.tool_time),
            "interrupted": self.interrupted,
        }


def _validate(ev):
    """Return an error code for the event's own fields, or None."""
    typ = ev["type"]
    if typ == "vad":
        if not isinstance(ev.get("speaking"), bool):
            return "bad_field"
    elif typ == "stt":
        if not isinstance(ev.get("text"), str) or not isinstance(ev.get("final"), bool):
            return "bad_field"
    elif typ == "agent_audio":
        if not isinstance(ev.get("playing"), bool):
            return "bad_field"
    elif typ == "tool":
        name = ev.get("name")
        if (not isinstance(name, str) or not name.strip()
                or ev.get("phase") not in ("start", "end")):
            return "bad_tool"
    elif typ == "config":
        # Decision: a config must only carry known settings, each a finite
        # number > 0; anything else rejects the whole config event.
        for key, val in ev.items():
            if key in ("t", "type"):
                continue
            if key not in SETTINGS or not _num(val) or val <= 0:
                return "bad_config"
    return None


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    settings = {
        "min_silence": min_silence,
        "slow_silence": slow_silence,
        "max_wait": max_wait,
        "interrupt_min": interrupt_min,
    }
    errors = []
    turns = []          # numbered turns, in order
    interrupts = []
    end_t = None
    last_t = None

    open_turn = None     # turn the user is currently producing (not yet replied)
    user_speaking = False
    agent_playing = False
    playing_turn = None  # turn whose reply audio is playing
    overlap = None       # {"start": t, "done": bool} while user talks over agent
    tools_open = {}      # name -> (turn, start_t)

    def numbered(turn):
        if turn.n is None:
            turn.n = len(turns) + 1
            turns.append(turn)

    def latest_turn():
        return turns[-1] if turns else None

    def latest_replied(t):
        for turn in reversed(turns):
            if turn.reply_at is not None and turn.reply_at <= t + _EPS:
                return turn
        return None

    def record_interrupt(at):
        overlap["done"] = True
        n = playing_turn.n if playing_turn is not None else None
        if playing_turn is not None:
            playing_turn.interrupted = True
        interrupts.append({"at": _r(at), "turn": n})

    def compute_deadline(turn, now):
        """Reply deadline after the user stopped, from the transcript so far."""
        if turn.user_end is None or user_speaking:
            turn.deadline = None
            return
        if turn.partial is not None or not turn.finals:
            # Only a partial (or nothing yet): wait up to max_wait.
            turn.deadline = turn.user_end + settings["max_wait"]
            return
        last = turn.finals[-1].rstrip()
        wait = settings["min_silence"] if last.endswith(FINISHED_ENDINGS) else settings["slow_silence"]
        # A final arriving late cannot move the decision into the past.
        turn.deadline = max(turn.user_end + wait, now)

    def fire_timers(t):
        """Fire everything due at or before time t (before handling the event at t)."""
        nonlocal open_turn
        if overlap is not None and not overlap["done"]:
            due = overlap["start"] + settings["interrupt_min"]
            if due <= t + _EPS:
                record_interrupt(due)
        if open_turn is not None and open_turn.deadline is not None \
                and open_turn.deadline <= t + _EPS:
            if open_turn.n is not None:
                open_turn.reply_at = open_turn.deadline
            # Decision: a speech segment with no transcript at all is noise and
            # produces no turn.
            open_turn.deadline = None
            open_turn = None

    for lineno, raw in enumerate(lines, start=1):
        if not isinstance(raw, str):
            errors.append((lineno, "bad_json"))
            continue
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        try:
            ev = json.loads(s)
        except (ValueError, RecursionError):
            errors.append((lineno, "bad_json"))
            continue
        if not isinstance(ev, dict):
            errors.append((lineno, "bad_json"))
            continue
        # Decision: once `end` is seen every further event is after_end,
        # whatever else is wrong with it.
        if end_t is not None:
            errors.append((lineno, "after_end"))
            continue
        t = ev.get("t")
        if not _num(t) or t < 0:
            errors.append((lineno, "bad_t"))
            continue
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in EVENT_TYPES:
            errors.append((lineno, "bad_type"))
            continue
        code = _validate(ev)
        if code:
            errors.append((lineno, code))
            continue
        # Decision: equal timestamps are fine; only going backwards is wrong.
        if last_t is not None and t < last_t:
            errors.append((lineno, "out_of_order"))
            continue

        fire_timers(t)
        last_t = t

        if typ == "end":
            end_t = t
        elif typ == "config":
            for key in SETTINGS:
                if key in ev:
                    settings[key] = ev[key]
        elif typ == "vad":
            speaking = ev["speaking"]
            if speaking and not user_speaking:
                user_speaking = True
                if open_turn is None:
                    open_turn = _Turn()
                open_turn.deadline = None  # user resumed: cancel pending reply
                if agent_playing and overlap is None:
                    overlap = {"start": t, "done": False}
            elif not speaking and user_speaking:
                user_speaking = False
                overlap = None
                if open_turn is not None:
                    open_turn.user_end = t
                    compute_deadline(open_turn, t)
        elif typ == "stt":
            text = ev["text"].strip()
            if open_turn is not None:
                if ev["final"]:
                    if text:
                        open_turn.finals.append(text)
                    open_turn.partial = None
                else:
                    open_turn.partial = text or None
                if open_turn.text:
                    numbered(open_turn)
                if open_turn.user_end is not None and not user_speaking:
                    compute_deadline(open_turn, t)
            # Decision: a transcript with no turn in progress (no speech seen)
            # is ignored.
            if overlap is not None and not overlap["done"] and not _is_backchannel(text):
                record_interrupt(t)
        elif typ == "agent_audio":
            playing = ev["playing"]
            if playing and not agent_playing:
                agent_playing = True
                turn = latest_replied(t)
                if turn is not None and turn.first_audio is None:
                    turn.first_audio = t
                    playing_turn = turn
                elif turn is not None:
                    playing_turn = turn
                else:
                    playing_turn = None
            elif not playing and agent_playing:
                agent_playing = False
                overlap = None
        elif typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                turn = latest_turn()
                if turn is None or name in tools_open:
                    # No turn to charge it to, or a second start of a running tool.
                    errors.append((lineno, "stray_tool"))
                    continue
                tools_open[name] = (turn, t)
                turn.tools.append(name)
            else:
                if name not in tools_open:
                    errors.append((lineno, "stray_tool"))
                    continue
                turn, start = tools_open.pop(name)
                turn.tool_time += t - start

    # End of log: fire timers that fall within the log.
    stop = end_t if end_t is not None else last_t
    if stop is not None:
        fire_timers(stop)
    # Decision: a pending decision past the end of the log stays reply_at None.
    # Tools still running are charged up to the end of the log.
    for name, (turn, start) in tools_open.items():
        if stop is not None and stop > start:
            turn.tool_time += stop - start

    errors.sort(key=lambda e: e[0])
    return {
        "turns": [turn.as_dict() for turn in turns],
        "interrupts": interrupts,
        "errors": errors,
        "end": end_t,
    }


def _fmt(x, width):
    return ("-" if x is None else "%.3f" % x).rjust(width)


def _percentile(values, p):
    """Nearest-rank percentile of a sorted non-empty list."""
    k = max(1, math.ceil(p / 100.0 * len(values)))
    return values[k - 1]


def report(result):
    turns = result.get("turns", []) or []
    interrupts = result.get("interrupts", []) or []
    errors = result.get("errors", []) or []
    out = [
        "TURN REPORT",
        "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
        " #  reply_at  latency  tools  int  text",
    ]
    for turn in turns:
        row = "%2d  %s  %s  %s  %-3s  %s" % (
            turn.get("n") or 0,
            _fmt(turn.get("reply_at"), 8),
            _fmt(turn.get("latency"), 7),
            _fmt(turn.get("tool_time"), 5),
            "yes" if turn.get("interrupted") else "no",
            turn.get("text") or "",
        )
        out.append(row.rstrip())
    lat = sorted(x["latency"] for x in turns if x.get("latency") is not None)
    if lat:
        out.append("latency p50: %.3f  p90: %.3f  max: %.3f"
                   % (_percentile(lat, 50), _percentile(lat, 90), lat[-1]))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for lineno, code in errors:
            out.append("  line %d: %s" % (lineno, code))
    return "\n".join(out)
