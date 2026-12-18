"""turn_replay: replay a voice agent's JSON Lines event log, turn by turn.

For every user turn it reports when the agent decided the user had finished
(``reply_at``) and how long the user waited before hearing the agent
(``latency = first_audio - user_end``). Standard library only.

Decisions taken where the brief is silent (all documented here):

* Line numbers are 1-based positions in ``lines`` (blank and ``#`` lines count).
* Checks per line, first failure wins: ``after_end`` (any event line after the
  first ``end``), ``bad_json`` (not JSON or not an object), ``bad_t`` (``t``
  missing, not a number, bool, NaN/inf or negative), ``bad_type`` (unknown or
  missing ``type``), ``out_of_order`` (``t`` below the latest accepted ``t``;
  equal is fine), then ``bad_field`` / ``bad_config`` / tool errors.
  A rejected line has no effect at all.
* A user turn is a stretch of speech (vad) plus its transcripts. It is decided
  once the user is silent and ``user_end + silence`` has been reached, where the
  silence is ``min_silence`` if the last final transcript ends in ``. ? !``,
  ``slow_silence`` if there is a final that does not, and ``max_wait`` if there
  is only a partial. The agent cannot decide before it has that transcript, so
  ``reply_at = max(user_end + silence, t of the deciding transcript)``. Speech
  that resumes before the deadline continues the same turn. Speech with no
  transcript text never becomes a turn. Transcripts arriving while no turn is
  open are ignored.
* The deadline fires before any event at the same or a later time. At an
  ``end`` event, a pending turn is kept only if its deadline is <= the end time.
  With no ``end`` event, pending turns are kept (the timer would have fired).
* ``first_audio`` is the first ``agent_audio playing=true`` after the turn is
  decided, before the next turn is decided; otherwise None and latency None.
* ``config`` may set any of the four settings to finite numbers > 0; unknown
  keys, bad values, or ``slow_silence < min_silence`` reject the whole event
  (``bad_config``). Accepted values apply from that time on, including to a
  pending turn.
* Interrupts: while agent audio plays and the user speaks at the same time,
  one interrupt is counted per audio playback, at ``overlap_start +
  interrupt_min`` once the overlap lasts that long, or at the time of a final
  transcript during the overlap that is not just a backchannel ("yeah", "ok",
  ...). It belongs to the latest decided turn when the audio started (``turn``
  None for audio before any turn), and marks that turn ``interrupted``.
* Tools belong to the latest decided turn at their ``start``. ``stray_tool``:
  a start with no decided turn, or an end with no open tool of that name.
  ``bad_tool``: a start while that name is already open, or a tool never
  ended (reported on its start line; its time is not counted). ``tools`` lists
  tool names in start order; ``tool_time`` sums completed durations.
* Times in the result are rounded to 6 decimals.
"""

import json
import math

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
BACKCHANNELS = {
    "yeah", "yea", "yes", "yep", "yup", "ok", "okay", "k", "uh huh", "uhhuh",
    "mhm", "mm", "mmhm", "mm hmm", "hmm", "hm", "right", "sure", "alright",
    "got it", "i see", "cool", "nice", "uh", "um", "ah", "oh",
}


def _num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:  # int too large to become a float
        return False


def _r(x):
    return None if x is None else round(x, 6)


def _normalize(text):
    out = []
    for ch in text.lower():
        out.append(ch if (ch.isalnum() or ch == "'") else " ")
    return " ".join("".join(out).replace("-", " ").split())


def _is_backchannel(text):
    norm = _normalize(text)
    if not norm:
        return True
    if norm in BACKCHANNELS:
        return True
    return all(w in BACKCHANNELS for w in norm.split())


def _check_settings(s):
    for k in SETTINGS:
        if not _num(s[k]) or s[k] <= 0:
            return False
    return s["slow_silence"] >= s["min_silence"]


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0,
           interrupt_min=0.3):
    cfg = {"min_silence": min_silence, "slow_silence": slow_silence,
           "max_wait": max_wait, "interrupt_min": interrupt_min}
    if not _check_settings(cfg):
        raise ValueError("settings must be finite numbers > 0 and "
                         "slow_silence >= min_silence")
    if isinstance(lines, (str, bytes)):
        lines = lines.decode("utf-8", "replace") if isinstance(lines, bytes) \
            else lines
        lines = lines.splitlines()

    turns, interrupts, errors = [], [], []
    end_t = None
    last_t = None

    user_speaking = False
    pending = None          # open user turn being built
    last_turn = None        # latest decided turn (dict)
    awaiting_audio = None   # decided turn still waiting for first audio
    audio_playing = False
    audio_start = None
    audio_turn = None       # turn dict owning the current playback
    playback_interrupted = False
    open_tools = {}         # name -> (start_t, line_no, turn)

    def new_pending():
        return {"finals": [], "partial": None, "partial_t": None,
                "final_t": None, "user_end": None, "start": None}

    def pending_text(p):
        if p["finals"]:
            return " ".join(p["finals"])
        return p["partial"]

    def deadline(p):
        if p is None or user_speaking or p["user_end"] is None:
            return None
        if p["finals"]:
            silence = (cfg["min_silence"] if p["finals"][-1][-1] in ".?!"
                       else cfg["slow_silence"])
            info_t = p["final_t"]
        elif p["partial"]:
            silence = cfg["max_wait"]
            info_t = p["partial_t"]
        else:
            return None
        return max(p["user_end"] + silence, info_t)

    def commit(at):
        nonlocal pending, last_turn, awaiting_audio
        p = pending
        turn = {"n": len(turns) + 1, "text": pending_text(p),
                "reply_at": at, "user_end": p["user_end"],
                "first_audio": None, "latency": None, "tools": [],
                "tool_time": 0.0, "interrupted": False}
        turns.append(turn)
        pending = None
        last_turn = turn
        awaiting_audio = turn

    def mark_interrupt(at):
        nonlocal playback_interrupted
        if playback_interrupted:
            return
        playback_interrupted = True
        interrupts.append({"at": at,
                           "turn": audio_turn["n"] if audio_turn else None})
        if audio_turn is not None:
            audio_turn["interrupted"] = True

    def overlap_start():
        if audio_playing and user_speaking and pending is not None:
            return max(audio_start, pending["start"])
        return None

    def advance(t):
        """Fire time-based things due at or before t."""
        o = overlap_start()
        if o is not None and not playback_interrupted \
                and o + cfg["interrupt_min"] <= t:
            mark_interrupt(o + cfg["interrupt_min"])
        d = deadline(pending)
        if d is not None and d <= t:
            commit(d)

    def end_overlap(t):
        o = overlap_start()
        if o is not None and not playback_interrupted \
                and t - o >= cfg["interrupt_min"]:
            mark_interrupt(o + cfg["interrupt_min"])

    for idx, raw in enumerate(lines, 1):
        if not isinstance(raw, str):
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", "replace")
            else:
                if end_t is not None:
                    errors.append((idx, "after_end"))
                else:
                    errors.append((idx, "bad_json"))
                continue
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if end_t is not None:
            errors.append((idx, "after_end"))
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
        if last_t is not None and t < last_t:
            errors.append((idx, "out_of_order"))
            continue

        # field validation before any state change
        if typ == "vad":
            if not isinstance(ev.get("speaking"), bool):
                errors.append((idx, "bad_field"))
                continue
        elif typ == "stt":
            if not isinstance(ev.get("text"), str) or \
                    not isinstance(ev.get("final"), bool):
                errors.append((idx, "bad_field"))
                continue
        elif typ == "agent_audio":
            if not isinstance(ev.get("playing"), bool):
                errors.append((idx, "bad_field"))
                continue
        elif typ == "tool":
            name, phase = ev.get("name"), ev.get("phase")
            if not isinstance(name, str) or not name.strip() or \
                    phase not in ("start", "end"):
                errors.append((idx, "bad_field"))
                continue
        elif typ == "config":
            new = dict(cfg)
            ok = True
            for k, v in ev.items():
                if k in ("t", "type"):
                    continue
                if k not in SETTINGS or not _num(v) or v <= 0:
                    ok = False
                    break
                new[k] = v
            if not ok or not _check_settings(new):
                errors.append((idx, "bad_config"))
                continue

        if typ == "tool":
            name, phase = ev["name"], ev["phase"]
            if phase == "start":
                if name in open_tools:
                    errors.append((idx, "bad_tool"))
                    continue
            else:
                if name not in open_tools:
                    errors.append((idx, "stray_tool"))
                    continue

        # event accepted
        last_t = t
        advance(t)

        if typ == "tool" and ev["phase"] == "start" and last_turn is None:
            errors.append((idx, "stray_tool"))
            continue

        if typ == "end":
            end_overlap(t)
            end_t = t
            pending = None
            for name, (st, ln, turn) in open_tools.items():
                errors.append((ln, "bad_tool"))
            open_tools = {}
            continue

        if typ == "vad":
            if ev["speaking"] and not user_speaking:
                if pending is None:
                    pending = new_pending()
                pending["start"] = t
                pending["user_end"] = None
                user_speaking = True
            elif not ev["speaking"] and user_speaking:
                end_overlap(t)
                user_speaking = False
                pending["user_end"] = t
        elif typ == "stt":
            text = ev["text"].strip()
            if pending is not None and text:
                if ev["final"]:
                    pending["finals"].append(text)
                    pending["final_t"] = t
                    pending["partial"] = None
                    if overlap_start() is not None and \
                            not _is_backchannel(text):
                        mark_interrupt(t)
                else:
                    if pending["partial"] is None:
                        pending["partial_t"] = t
                    pending["partial"] = text
        elif typ == "agent_audio":
            if ev["playing"] and not audio_playing:
                audio_playing = True
                audio_start = t
                audio_turn = last_turn
                playback_interrupted = False
                if awaiting_audio is not None:
                    awaiting_audio["first_audio"] = t
                    awaiting_audio["latency"] = t - awaiting_audio["user_end"]
                    awaiting_audio = None
            elif not ev["playing"] and audio_playing:
                end_overlap(t)
                audio_playing = False
                audio_start = None
        elif typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                open_tools[name] = (t, idx, last_turn)
                last_turn["tools"].append(name)
            else:
                st, ln, turn = open_tools.pop(name)
                turn["tool_time"] += t - st
        elif typ == "config":
            cfg = new

    if end_t is None:
        # log stopped without an end event: timers would still fire
        if pending is not None and not user_speaking:
            d = deadline(pending)
            if d is not None:
                commit(d)
        for name, (st, ln, turn) in open_tools.items():
            errors.append((ln, "bad_tool"))

    for turn in turns:
        for k in ("reply_at", "user_end", "first_audio", "latency",
                  "tool_time"):
            turn[k] = _r(turn[k])
    for it in interrupts:
        it["at"] = _r(it["at"])
    errors.sort(key=lambda e: e[0])
    return {"turns": turns, "interrupts": interrupts, "errors": errors,
            "end": _r(end_t)}


def _fmt(x):
    return "-" if x is None else "%.3f" % x


def _pct(sorted_vals, p):
    k = max(1, math.ceil(p * len(sorted_vals)))
    return sorted_vals[k - 1]


def report(result):
    turns = result.get("turns", []) or []
    interrupts = result.get("interrupts", []) or []
    errors = result.get("errors", []) or []
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d"
           % (len(turns), len(interrupts), len(errors)),
           " #  reply_at  latency  tools  int  text"]
    for tr in turns:
        text = " ".join(str(tr.get("text") or "").split())
        out.append("%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n"), _fmt(tr.get("reply_at")), _fmt(tr.get("latency")),
            _fmt(tr.get("tool_time") or 0.0),
            "yes" if tr.get("interrupted") else "no", text))
    lats = sorted(tr["latency"] for tr in turns
                  if tr.get("latency") is not None)
    if lats:
        out.append("latency p50: %s  p90: %s  max: %s" % (
            _fmt(_pct(lats, 0.5)), _fmt(_pct(lats, 0.9)), _fmt(lats[-1])))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
