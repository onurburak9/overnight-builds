"""turn_replay: replay a voice agent's JSON Lines event log, turn by turn.

Decisions made where the brief is silent (documented so behaviour is predictable):

* Line numbers are 1-based positions in ``lines``. Blank lines and lines whose first
  non-blank character is ``#`` are skipped silently.
* Error checks run in this order and the first failing one is recorded; the event is
  then ignored entirely: ``bad_json`` (not JSON / not an object / not a string),
  ``bad_t`` (``t`` missing, not a real number, bool, non-finite or negative),
  ``bad_type`` (unknown or missing ``type``), ``after_end`` (any event after the first
  ``end``), ``out_of_order`` (``t`` smaller than the last accepted event's ``t``; equal
  is fine), then per-type checks: ``bad_field`` for vad/stt/agent_audio fields,
  ``bad_config``, ``bad_tool`` / ``stray_tool`` for tool events.
* Timers (reply deadlines, interrupt timers) fire when an accepted event with
  ``t >= deadline`` is seen (the ``end`` event included), before that event is
  applied. A reply wait still pending when the log finishes (``end`` or last line,
  user not speaking) becomes a turn at its computed deadline; a pending interrupt
  timer that no event reaches does not fire.
* Settings changed by ``config`` apply to waits/timers started afterwards; an
  already pending deadline keeps its value.
* Transcripts arriving when no user segment is open (no vad, or after the reply was
  decided) are ignored: a turn's text is what was known when the reply was decided.
* Reply deadline, measured from ``user_end`` (the vad speaking->false time) and
  recomputed whenever a transcript arrives while waiting: last stt of the turn is a
  final ending in ``.``/``?``/``!`` -> ``min_silence``; a final not ending so ->
  ``slow_silence``; a partial (or no transcript at all) -> ``max_wait``. If a
  transcript arrives after the recomputed deadline already passed, the reply is
  decided at that transcript's time. If the user speaks again before the deadline,
  the wait is cancelled and the turn continues.
* Turn text: the turn's final transcripts joined by single spaces, plus a trailing
  pending partial if one was never finalised.
* An interrupt happens while agent audio is playing and the user speaks over it:
  either the overlap lasts ``interrupt_min`` seconds (``at`` = overlap start +
  interrupt_min) or a transcript with real words (not only backchannel words such as
  "yeah"/"ok") arrives for speech that overlapped the audio (``at`` = that stt's t).
  On interrupt the agent audio is treated as stopped; the turn being spoken over
  (latest turn, or ``None`` if there is none) gets ``interrupted: True``. Speech that
  overlapped audio, ended while audio still played and caused no interrupt is a
  backchannel: everything it added (including transcripts that arrived during it) is
  discarded and any reply wait it interrupted is restored.
* ``first_audio`` is the start of agent audio heard after ``user_end``: either audio
  that started after ``user_end`` and is still playing when the turn is decided, or
  the first agent_audio playing=true at or after ``reply_at``. Tool calls started
  before any turn exists, or while the user's next turn is open (speaking or waiting
  for the reply decision), belong to that upcoming turn; otherwise to the latest
  turn. Tools of a turn that never materialises are dropped. ``tools`` lists names in start order;
  ``tool_time`` sums completed call durations. ``stray_tool``: an end with no open
  call of that name. ``bad_tool``: bad name/phase, a second start of a name already
  open, or a call still open when the log finishes (reported on its start line).
* ``config`` may set any of the four settings (flat keys); an unknown key, a
  non-positive / non-numeric value, no setting at all, or a result violating
  ``min_silence <= slow_silence <= max_wait`` is ``bad_config`` and the whole event
  is ignored. Invalid arguments to ``replay`` raise ``ValueError``.
* Times derived by arithmetic are rounded to 6 decimals to remove float noise.
* ``report`` uses nearest-rank percentiles over turns that have a latency.
"""

import json
import math

__all__ = ["replay", "report"]

_SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
_BACKCHANNEL = {
    "yeah", "yea", "yes", "yep", "yup", "ok", "okay", "k", "uh", "huh", "uh-huh",
    "uhhuh", "mhm", "mm", "mmm", "hmm", "hm", "right", "sure", "ah", "oh", "um",
    "aha", "alright", "cool", "got", "it", "i", "see",
}


def _r(x):
    return round(x, 6)


def _is_num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:  # int too large for a float
        return False


def _is_real_speech(text):
    words = []
    for raw in text.lower().split():
        w = raw.strip(".,!?;:\"'()[]-…‘’“”«»")
        if w:
            words.append(w)
    return any(w not in _BACKCHANNEL for w in words)


def _check_settings(s):
    for k in _SETTINGS:
        if not _is_num(s[k]) or s[k] <= 0:
            return False
    return s["min_silence"] <= s["slow_silence"] <= s["max_wait"]


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    settings = {
        "min_silence": min_silence,
        "slow_silence": slow_silence,
        "max_wait": max_wait,
        "interrupt_min": interrupt_min,
    }
    if not _check_settings(settings):
        raise ValueError("invalid settings")

    if isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except TypeError:
        lines = []

    turns = []
    interrupts = []
    errors = []
    end_t = None
    last_t = None

    # user state
    speaking = False
    seg_overlapped = False  # current/last segment overlapped agent audio
    seg_backchannel = False  # last segment discarded as backchannel
    finals = []
    partial = None
    last_final_kind = None  # "final" / "partial" / None for latest stt in turn
    user_end = None
    last_vad_end = None
    waiting = False  # reply deadline pending
    deadline = None
    seg_snapshot = None  # user state at the start of the current vad segment

    # agent state
    playing = False
    overlap_start = None
    interrupt_timer = None
    playback_interrupted = False
    play_start = None

    open_tools = {}  # name -> (start_t, line_no, holder dict)
    # tools started before the next turn exists; this dict becomes that turn
    pending = {"tools": [], "tool_time": 0.0}

    def calc_deadline():
        if last_final_kind == "final":
            last = finals[-1] if finals else ""
            if last.rstrip().endswith((".", "?", "!")):
                return _r(user_end + settings["min_silence"])
            return _r(user_end + settings["slow_silence"])
        return _r(user_end + settings["max_wait"])

    def turn_text():
        parts = list(finals)
        if partial:
            parts.append(partial)
        return " ".join(p for p in parts if p)

    def make_turn(at):
        nonlocal finals, partial, last_final_kind, waiting, deadline, user_end, pending
        turn = pending  # keeps tools started while this turn was still pending
        pending = {"tools": [], "tool_time": 0.0}
        tools, tool_time = turn["tools"], turn["tool_time"]
        turn.clear()
        turn.update({
            "n": len(turns) + 1,
            "text": turn_text(),
            "reply_at": _r(at),
            "user_end": user_end,
            "first_audio": None,
            "latency": None,
            "tools": tools,
            "tool_time": tool_time,
            "interrupted": False,
        })
        # agent audio that started after the user stopped and is still playing
        if playing and play_start is not None and user_end is not None \
                and play_start >= user_end:
            turn["first_audio"] = play_start
            turn["latency"] = _r(play_start - user_end)
        turns.append(turn)
        finals = []
        partial = None
        last_final_kind = None
        waiting = False
        deadline = None
        user_end = None

    def do_interrupt(at):
        nonlocal playing, overlap_start, interrupt_timer, playback_interrupted
        turn = turns[-1]["n"] if turns else None
        interrupts.append({"at": _r(at), "turn": turn})
        if turns:
            turns[-1]["interrupted"] = True
        playing = False
        overlap_start = None
        interrupt_timer = None
        playback_interrupted = True

    def fire_timers(t):
        nonlocal interrupt_timer
        while True:
            cands = []
            if waiting and deadline is not None and deadline <= t:
                cands.append((deadline, 0))
            if interrupt_timer is not None and interrupt_timer <= t:
                cands.append((interrupt_timer, 1))
            if not cands:
                return
            at, kind = min(cands)
            if kind == 0:
                make_turn(at)
            else:
                do_interrupt(at)

    def start_overlap(t):
        nonlocal overlap_start, interrupt_timer, seg_overlapped
        overlap_start = t
        interrupt_timer = _r(t + settings["interrupt_min"])
        seg_overlapped = True

    for idx, raw in enumerate(lines):
        ln = idx + 1
        if not isinstance(raw, str):
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", "replace")
            else:
                errors.append((ln, "bad_json"))
                continue
        s = raw.strip().lstrip("\ufeff").strip()
        if not s or s.startswith("#"):
            continue
        try:
            ev = json.loads(s)
        except (ValueError, RecursionError):
            errors.append((ln, "bad_json"))
            continue
        if not isinstance(ev, dict):
            errors.append((ln, "bad_json"))
            continue
        t = ev.get("t")
        if not _is_num(t) or t < 0:
            errors.append((ln, "bad_t"))
            continue
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in _TYPES:
            errors.append((ln, "bad_type"))
            continue
        if end_t is not None:
            errors.append((ln, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((ln, "out_of_order"))
            continue

        # per-type validation before accepting
        if typ == "vad":
            if not isinstance(ev.get("speaking"), bool):
                errors.append((ln, "bad_field"))
                continue
        elif typ == "stt":
            if not isinstance(ev.get("text"), str) or not isinstance(ev.get("final"), bool):
                errors.append((ln, "bad_field"))
                continue
        elif typ == "agent_audio":
            if not isinstance(ev.get("playing"), bool):
                errors.append((ln, "bad_field"))
                continue
        elif typ == "tool":
            name = ev.get("name")
            phase = ev.get("phase")
            if not isinstance(name, str) or not name or phase not in ("start", "end"):
                errors.append((ln, "bad_tool"))
                continue
            if phase == "start" and name in open_tools:
                errors.append((ln, "bad_tool"))
                continue
            if phase == "end" and name not in open_tools:
                errors.append((ln, "stray_tool"))
                continue
        elif typ == "config":
            keys = [k for k in ev if k not in ("t", "type")]
            new = dict(settings)
            ok = bool(keys)
            for k in keys:
                if k not in _SETTINGS:
                    ok = False
                    break
                new[k] = ev[k]
            if not ok or not _check_settings(new):
                errors.append((ln, "bad_config"))
                continue

        last_t = t
        fire_timers(t)

        if typ == "end":
            end_t = t
            continue

        if typ == "config":
            for k in _SETTINGS:
                if k in ev:
                    settings[k] = ev[k]
            continue

        if typ == "vad":
            sp = ev["speaking"]
            if sp and not speaking:
                speaking = True
                seg_overlapped = False
                seg_backchannel = False
                seg_snapshot = (list(finals), partial, last_final_kind,
                                waiting, deadline, user_end)
                if waiting:  # user resumed: cancel the reply wait, same turn
                    waiting = False
                    deadline = None
                if playing:
                    start_overlap(t)
            elif not sp and speaking:
                speaking = False
                last_vad_end = t
                interrupt_timer = None
                overlap_start = None
                if playing and seg_overlapped:
                    # spoke over the agent briefly; agent still talking: backchannel.
                    # Drop what this segment added and restore any pending wait.
                    seg_backchannel = True
                    if seg_snapshot is not None:
                        (finals, partial, last_final_kind,
                         waiting, deadline, user_end) = seg_snapshot
                        finals = list(finals)
                        if waiting and deadline is not None and deadline <= t:
                            make_turn(deadline)
                else:
                    user_end = t
                    waiting = True
                    deadline = calc_deadline()
                    if deadline <= t:
                        make_turn(t)
            continue

        if typ == "stt":
            text = ev["text"].strip()
            final = ev["final"]
            # real words over the agent's audio -> interrupt
            if playing and (seg_overlapped and (speaking or seg_backchannel)) \
                    and _is_real_speech(text):
                do_interrupt(t)
                if seg_backchannel:
                    # the speech turned out real: keep it as a pending segment
                    seg_backchannel = False
                    if not speaking:
                        user_end = last_vad_end if last_vad_end is not None else t
                        waiting = True
            if seg_backchannel and not speaking:
                continue
            if not speaking and not waiting:
                continue  # transcript not tied to any open user segment
            if final:
                if text:
                    finals.append(text)
                partial = None
                last_final_kind = "final"
            else:
                partial = text or None
                last_final_kind = "partial"
            if waiting:
                deadline = calc_deadline()
                if deadline <= t:
                    make_turn(t)
            continue

        if typ == "agent_audio":
            pl = ev["playing"]
            if pl and not playing:
                playing = True
                play_start = t
                playback_interrupted = False
                if turns and turns[-1]["first_audio"] is None and t >= turns[-1]["reply_at"]:
                    turns[-1]["first_audio"] = t
                    turns[-1]["latency"] = _r(t - turns[-1]["user_end"])
                if speaking:
                    start_overlap(t)
            elif not pl and playing:
                playing = False
                play_start = None
                overlap_start = None
                interrupt_timer = None
            continue

        if typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                # before any turn, or while the user's next turn is open
                # (speaking or awaiting the reply decision): the upcoming turn
                if not turns or waiting or (speaking and not seg_backchannel):
                    holder = pending
                else:
                    holder = turns[-1]
                holder["tools"].append(name)
                open_tools[name] = (t, ln, holder)
            else:
                st, _sln, holder = open_tools.pop(name)
                holder["tool_time"] = _r(holder["tool_time"] + (t - st))
            continue

    # log finished: a reply wait still pending becomes a turn at its deadline
    if waiting and deadline is not None and not speaking:
        make_turn(deadline)

    for name, (_st, sln, _turn) in open_tools.items():
        errors.append((sln, "bad_tool"))
    errors.sort(key=lambda e: e[0])

    return {"turns": turns, "interrupts": interrupts, "errors": errors, "end": end_t}


def _nearest_rank(sorted_vals, q):
    k = max(1, math.ceil(q * len(sorted_vals)))
    return sorted_vals[k - 1]


def report(result):
    result = result if isinstance(result, dict) else {}
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []

    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
           " #  reply_at  latency  tools  int  text"]

    def fmt(v, width):
        if v is None:
            return "-".rjust(width)
        return ("%.3f" % v).rjust(width)

    lats = []
    for tr in turns:
        lat = tr.get("latency")
        if lat is not None:
            lats.append(lat)
        row = "%s  %s  %s  %s  %s  %s" % (
            str(tr.get("n", "")).rjust(2),
            fmt(tr.get("reply_at"), 8),
            fmt(lat, 7),
            fmt(tr.get("tool_time") or 0.0, 5),
            ("yes" if tr.get("interrupted") else "no").ljust(3),
            " ".join(str(tr.get("text") or "").split()),
        )
        out.append(row.rstrip())

    if lats:
        sv = sorted(lats)
        out.append("latency p50: %.3f  p90: %.3f  max: %.3f"
                   % (_nearest_rank(sv, 0.5), _nearest_rank(sv, 0.9), sv[-1]))
    else:
        out.append("latency p50: -  p90: -  max: -")

    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append("  line %s: %s" % (ln, code))
    else:
        out.append("errors: none")
    return "\n".join(out)
