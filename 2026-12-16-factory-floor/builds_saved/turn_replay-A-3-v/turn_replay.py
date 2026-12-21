"""turn_replay: replay a voice agent's JSON Lines event log, turn by turn.

For every user turn it works out when the agent decided the user had finished
(``reply_at``), when the agent's audio first played (``first_audio``) and how
long the user waited (``latency = first_audio - user_end``).  It also counts
barge-in interrupts, tool time per turn, and every bad log line.

Decisions taken where the brief is silent (all documented here):

Parsing (line numbers are 1-based positions in ``lines``)
  * Blank lines and lines whose first non-space character is ``#`` are skipped.
  * Once an ``end`` event has been accepted, every further non-skipped line is
    ``after_end`` (no other check is made on it).
  * Checks, first failure wins: ``bad_json`` (not a string, not JSON, or not a
    JSON object), ``bad_t`` (missing, not an int/float, bool, NaN/inf or
    negative), ``bad_type`` (missing or unknown type), ``out_of_order``
    (t smaller than the last accepted event's t; equal is fine), then the
    type's own checks: ``bad_field`` (wrong/missing field), ``bad_config``,
    ``stray_tool``, ``bad_tool``.  A rejected line has no effect at all.
  * vad: ``speaking`` must be a bool.  stt: ``text`` a str and ``final`` a
    bool.  agent_audio: ``playing`` a bool.  tool: ``name`` a non-empty str
    and ``phase`` a str, else ``bad_field``; a phase other than "start"/"end",
    or a start of a tool name that is already running, is ``bad_tool``; an end
    of a tool name that is not running is ``stray_tool``.
  * config: every key other than ``t``/``type`` must be one of the four
    settings and every value a finite number (not bool); min_silence,
    slow_silence and max_wait must be > 0 and interrupt_min >= 0.  Otherwise
    the whole config event is rejected as ``bad_config``.  A valid config
    applies from its time on (pending reply deadlines are recomputed).

Turns
  * A turn opens when the user starts speaking (vad true) and no turn is open.
    vad true while a turn is open and not yet replied (user resumed during the
    silence) continues the same turn.  Repeated vad states are ignored.
  * ``user_end`` is the time of the latest vad false of the turn.
  * stt events belong to the open turn; stt with no open turn is ignored.
    ``text`` is the turn's final transcripts joined by single spaces, plus the
    latest partial that came after the last final (if any).
  * While the user is silent the reply deadline is ``user_end`` plus:
    min_silence if the latest transcript is final and its text (right-
    stripped) ends in ``.``, ``?`` or ``!``; slow_silence if it is final but
    does not; max_wait if the latest transcript is partial or there is none.
  * The turn is replied (``reply_at`` = deadline) as soon as an accepted event
    has t >= deadline; the reply is taken before that event is applied.
  * An ``end`` event earlier than the deadline means no reply (``reply_at``
    None).  If the log simply stops without an ``end`` event, a pending
    deadline still fires.  A turn where the user is still speaking at the end
    has ``user_end``/``reply_at`` None.
  * ``first_audio`` is the first agent_audio playing=true at or after the
    turn's reply_at and before the user opens another turn.
  * ``latency`` is None when either end is missing.
  * Tools are charged to the latest opened turn at their start (no turn: not
    counted).  ``tools`` lists names in start order; ``tool_time`` sums the
    durations (overlapping calls are both counted).  A tool still running at
    the end is closed at the ``end`` time, or at the last accepted t.

Interrupts
  * A user speech segment overlaps the agent when the user speaks while agent
    audio is playing.  An interrupt is counted once per segment when either
    the overlap time reaches interrupt_min (``at`` = the moment it does) or a
    final transcript of that segment (arriving before the next vad true) has
    a word that is not a backchannel such as "yeah"/"ok" (``at`` = its t).
  * ``turn`` is the turn whose reply audio was playing (the latest turn that
    got a first_audio), or None for audio before any reply; that turn gets
    ``interrupted`` = True.

Times in the result are rounded to 9 decimals to drop float noise.
"""

import json
import math

__all__ = ["replay", "report"]

_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
_SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
_BACKCHANNEL = frozenset(
    """yeah yea yes yep yup ok okay k sure right alright uh huh uhhuh uh-huh
    mhm mm mmm hmm hm um uh ah oh cool great nice fine got it gotcha i see
    totally exactly""".split()
)
_STRIP = ".,!?;:'\"()[]-…"


def _num(x):
    return (isinstance(x, (int, float)) and not isinstance(x, bool)
            and math.isfinite(x))


def _r(x):
    return None if x is None else round(x, 9)


def _is_backchannel(text):
    words = [w.strip(_STRIP) for w in text.lower().split()]
    words = [w for w in words if w]
    return all(w in _BACKCHANNEL for w in words)


def _check_settings(s):
    for k in ("min_silence", "slow_silence", "max_wait"):
        if not _num(s[k]) or s[k] <= 0:
            return False
    return _num(s["interrupt_min"]) and s["interrupt_min"] >= 0


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0,
           interrupt_min=0.3):
    settings = {"min_silence": min_silence, "slow_silence": slow_silence,
                "max_wait": max_wait, "interrupt_min": interrupt_min}
    if not _check_settings(settings):
        raise ValueError("invalid settings")

    if lines is None:
        lines = []
    elif isinstance(lines, str):
        lines = lines.splitlines()

    turns, interrupts, errors = [], [], []
    st = {
        "end": None, "last_t": None,
        "open": None,            # turn dict open (not yet replied)
        "finals": [], "partial": None, "last_final": None,  # transcript state
        "speaking": False, "deadline": None,
        "await_audio": None,     # replied turn waiting for first audio
        "playing": False, "playing_turn": None,
        "seg": None,             # current/last user speech segment
        "tools": {},             # name -> (start_t, turn)
    }

    def finish_turn_text(turn):
        parts = list(st["finals"])
        if st["partial"] is not None:
            parts.append(st["partial"])
        turn["text"] = " ".join(parts)

    def recompute_deadline():
        turn = st["open"]
        if turn is None or st["speaking"] or turn["user_end"] is None:
            st["deadline"] = None
            return
        if st["partial"] is None and st["last_final"] is not None:
            if st["last_final"].rstrip().endswith((".", "?", "!")):
                wait = settings["min_silence"]
            else:
                wait = settings["slow_silence"]
        else:
            wait = settings["max_wait"]
        st["deadline"] = turn["user_end"] + wait

    def fire():
        turn = st["open"]
        turn["reply_at"] = _r(st["deadline"])
        finish_turn_text(turn)
        st["open"] = None
        st["deadline"] = None
        st["await_audio"] = turn

    def interrupt(at):
        seg = st["seg"]
        seg["counted"] = True
        n = seg["turn"]
        interrupts.append({"at": _r(at), "turn": n})
        if n is not None:
            turns[n - 1]["interrupted"] = True

    def advance(t):
        """Move the clock to t: fire deadlines, accrue overlap."""
        if st["deadline"] is not None and t >= st["deadline"]:
            fire()
        seg = st["seg"]
        if (seg is not None and not seg["counted"] and st["speaking"]
                and st["playing"]):
            need = settings["interrupt_min"] - seg["overlap"]
            if t - seg["since"] >= need:
                interrupt(seg["since"] + need)
            else:
                seg["overlap"] += t - seg["since"]
                seg["since"] = t
        elif seg is not None:
            seg["since"] = t

    def start_overlap_check(t):
        # called after a state change that may begin overlap
        seg = st["seg"]
        if seg is not None:
            seg["since"] = t
            if (not seg["overlapped"] and st["speaking"]
                    and st["playing"]):
                seg["overlapped"] = True
                seg["turn"] = (st["playing_turn"]["n"]
                               if st["playing_turn"] else None)
            if (not seg["counted"] and st["speaking"] and st["playing"]
                    and seg["overlap"] >= settings["interrupt_min"]):
                interrupt(t)

    for idx, raw in enumerate(lines, 1):
        if isinstance(raw, str) and (not raw.strip()
                                     or raw.strip().startswith("#")):
            continue
        if st["end"] is not None:
            errors.append((idx, "after_end"))
            continue
        if not isinstance(raw, str):
            errors.append((idx, "bad_json"))
            continue
        try:
            ev = json.loads(raw)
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
        if not isinstance(typ, str) or typ not in _TYPES:
            errors.append((idx, "bad_type"))
            continue
        if st["last_t"] is not None and t < st["last_t"]:
            errors.append((idx, "out_of_order"))
            continue

        # Type-specific validation (no state change yet).
        code = None
        if typ == "vad":
            if not isinstance(ev.get("speaking"), bool):
                code = "bad_field"
        elif typ == "stt":
            if (not isinstance(ev.get("text"), str)
                    or not isinstance(ev.get("final"), bool)):
                code = "bad_field"
        elif typ == "agent_audio":
            if not isinstance(ev.get("playing"), bool):
                code = "bad_field"
        elif typ == "tool":
            name, phase = ev.get("name"), ev.get("phase")
            if (not isinstance(name, str) or not name
                    or not isinstance(phase, str)):
                code = "bad_field"
            elif phase not in ("start", "end"):
                code = "bad_tool"
            elif phase == "start" and name in st["tools"]:
                code = "bad_tool"
            elif phase == "end" and name not in st["tools"]:
                code = "stray_tool"
        elif typ == "config":
            new = dict(settings)
            ok = True
            for k, v in ev.items():
                if k in ("t", "type"):
                    continue
                if k not in _SETTINGS:
                    ok = False
                    break
                new[k] = v
            if not ok or not _check_settings(new):
                code = "bad_config"
        if code:
            errors.append((idx, code))
            continue

        # Accepted: advance the clock, then apply.
        advance(t)
        st["last_t"] = t

        if typ == "end":
            st["end"] = t

        if typ == "vad":
            sp = ev["speaking"]
            if sp and not st["speaking"]:
                st["speaking"] = True
                if st["open"] is None:
                    turn = {"n": len(turns) + 1, "text": "", "reply_at": None,
                            "user_end": None, "first_audio": None,
                            "latency": None, "tools": [], "tool_time": 0.0,
                            "interrupted": False}
                    turns.append(turn)
                    st["open"] = turn
                    st["finals"], st["partial"] = [], None
                    st["last_final"] = None
                    st["await_audio"] = None
                st["deadline"] = None
                st["seg"] = {"overlap": 0.0, "since": t, "counted": False,
                             "turn": None, "overlapped": False}
                start_overlap_check(t)
            elif not sp and st["speaking"]:
                st["speaking"] = False
                st["open"]["user_end"] = _r(t)
                recompute_deadline()
                start_overlap_check(t)
        elif typ == "stt":
            if st["open"] is not None:
                if ev["final"]:
                    st["finals"].append(ev["text"])
                    st["last_final"] = ev["text"]
                    st["partial"] = None
                else:
                    st["partial"] = ev["text"]
                finish_turn_text(st["open"])
                recompute_deadline()
            seg = st["seg"]
            if (ev["final"] and seg is not None and not seg["counted"]
                    and seg["overlapped"]
                    and not _is_backchannel(ev["text"])):
                interrupt(t)
        elif typ == "agent_audio":
            pl = ev["playing"]
            if pl and not st["playing"]:
                st["playing"] = True
                aw = st["await_audio"]
                if aw is not None:
                    aw["first_audio"] = _r(t)
                    if aw["user_end"] is not None:
                        aw["latency"] = _r(t - aw["user_end"])
                    st["await_audio"] = None
                    st["playing_turn"] = aw
                start_overlap_check(t)
            elif not pl and st["playing"]:
                st["playing"] = False
                start_overlap_check(t)
        elif typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                cur = st["open"] if st["open"] is not None else (
                    turns[-1] if turns else None)
                if cur is not None:
                    cur["tools"].append(name)
                st["tools"][name] = (t, cur)
            else:
                start_t, cur = st["tools"].pop(name)
                if cur is not None:
                    cur["tool_time"] = _r(cur["tool_time"] + (t - start_t))
        elif typ == "config":
            for k, v in ev.items():
                if k in _SETTINGS:
                    settings[k] = v
            recompute_deadline()

    # End of log.
    stop = st["end"] if st["end"] is not None else st["last_t"]
    if st["end"] is None and st["deadline"] is not None:
        fire()
    if st["open"] is not None:
        finish_turn_text(st["open"])
    for name, (start_t, cur) in st["tools"].items():
        if cur is not None and stop is not None:
            cur["tool_time"] = _r(cur["tool_time"] + (stop - start_t))

    return {"turns": turns, "interrupts": interrupts, "errors": errors,
            "end": _r(st["end"])}


def _f(x):
    return "-" if x is None else "%.3f" % x


def _pct(vals, p):
    k = max(1, math.ceil(p * len(vals)))
    return vals[k - 1]


def report(result):
    turns = result.get("turns", [])
    ints = result.get("interrupts", [])
    errs = result.get("errors", [])
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d"
           % (len(turns), len(ints), len(errs)),
           " #  reply_at  latency  tools  int  text"]
    for tr in turns:
        out.append("%2d  %8s  %7s  %5s  %-3s  %s" % (
            tr["n"], _f(tr.get("reply_at")), _f(tr.get("latency")),
            _f(tr.get("tool_time")), "yes" if tr.get("interrupted") else "no",
            tr.get("text", "")))
    lats = sorted(tr["latency"] for tr in turns
                  if tr.get("latency") is not None)
    if lats:
        out.append("latency p50: %.3f  p90: %.3f  max: %.3f"
                   % (_pct(lats, 0.5), _pct(lats, 0.9), lats[-1]))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errs:
        out.append("errors:")
        for ln, code in errs:
            out.append("  line %d: %s" % (ln, code))
    return "\n".join(out)
