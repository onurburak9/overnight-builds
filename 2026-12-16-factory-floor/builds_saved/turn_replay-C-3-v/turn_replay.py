"""turn_replay: replay a voice agent's JSON Lines event log into per-turn timing.

Decisions where the brief is silent (see report() / replay() docstrings):

* Line numbers are 1-based positions in ``lines``; blank lines and lines whose
  first non-space character is ``#`` are skipped.
* Validation order per line: bad_json, bad_t, bad_type, bad_field / bad_config,
  after_end, out_of_order, then stray_tool / bad_tool. A rejected line has no
  other effect. Equal timestamps are in order.
* Silence after the user stops: latest transcript of the turn is final and ends
  in . ? ! -> min_silence; final otherwise (an empty final counts as not
  finished) -> slow_silence; partial or none -> max_wait. The silence is never
  more than max_wait. reply_at is user_end + silence, but never before the
  transcript that decided it arrived, nor before a config event that changed
  the settings while the reply was pending. Speech resuming strictly before
  reply_at (and before any agent audio for the turn) continues the same turn.
* After an ``end`` event, replies due after it never happen (reply_at None).
  Without an ``end`` event, pending replies are resolved at their deadline.
* first_audio: when agent audio starts, it is credited to the latest turn the
  user has finished speaking (or the previous one while the user is mid-turn),
  if that turn has no first_audio yet. Audio already playing when a turn ends
  gives that turn no first_audio (no start was seen).
* Interrupt: the user and the agent talk at the same time (either may start
  first). It counts once per overlap if the overlap lasts interrupt_min seconds
  (at = start + interrupt_min, never before a config event that changed
  interrupt_min, and without ``end`` never past the last event) or a final
  transcript that is not only backchannel words arrives while both still
  overlap (at = its t). The turn is the one the playing audio answers, or the
  user's current turn when the audio answers no turn (e.g. a greeting).
* Config settings, and replay()'s keyword arguments, must be finite numbers
  >= 0 (max_wait > 0); invalid keyword values fall back to the defaults.
* Tools belong to the latest turn. A tool event with no turn yet, or an end
  without an open start, is stray_tool; a second start of an open tool, or a
  start never ended, is bad_tool (that tool is not counted). A malformed tool
  event (no name, phase not start/end) is bad_field, like other types.
"""

import json
import math

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
BACKCHANNEL = {
    "yeah", "yea", "yes", "yep", "yup", "ok", "okay", "k", "uh-huh", "uh",
    "huh", "mhm", "mm", "mmm", "hm", "hmm", "mm-hmm", "right", "sure", "ah",
    "oh", "cool", "alright",
}
BACKCHANNEL_PHRASES = {"got it", "i see", "uh huh", "mm hmm", "all right"}


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    try:
        return math.isfinite(float(v))
    except OverflowError:       # ints beyond float range
        return False


def _setting_ok(k, v):
    return _num(v) and v >= 0 and not (k == "max_wait" and v <= 0)


def _is_backchannel(text):
    words = []
    for w in text.lower().split():
        w = w.strip(".,!?;:\"'()")
        if w:
            words.append(w)
    if not words:
        return True
    if " ".join(words) in BACKCHANNEL_PHRASES:
        return True
    return all(w in BACKCHANNEL for w in words)


def _round(x):
    return None if x is None else round(x, 6)


def _validate(ev):
    """Return an error code for a parsed event, or None."""
    if not isinstance(ev, dict):
        return "bad_json"
    t = ev.get("t")
    if not _num(t) or t < 0:
        return "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in TYPES:
        return "bad_type"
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
        if not isinstance(name, str) or not name.strip():
            return "bad_field"
        if ev.get("phase") not in ("start", "end"):
            return "bad_field"
    elif typ == "config":
        found = False
        for k in SETTINGS:
            if k in ev:
                found = True
                if not _setting_ok(k, ev[k]):
                    return "bad_config"
        if not found:
            return "bad_config"
    return None


class _Turn:
    def __init__(self, n):
        self.n = n
        self.finals = []
        self.partial = None
        self.last_final = None  # True if latest stt was final
        self.final_text = ""    # text of the latest final (may be empty)
        self.floor = None       # reply cannot be decided before this time
        self.state_t = None     # time of the latest stt
        self.user_end = None
        self.reply_at = None
        self.first_audio = None
        self.tools = []
        self.tool_time = 0.0
        self.interrupted = False
        self.pending = False

    def text(self):
        if self.finals:
            return " ".join(self.finals).strip()
        return (self.partial or "").strip()

    def as_dict(self):
        latency = None
        if self.first_audio is not None and self.user_end is not None:
            latency = self.first_audio - self.user_end
        return {
            "n": self.n,
            "text": self.text(),
            "reply_at": _round(self.reply_at),
            "user_end": _round(self.user_end),
            "first_audio": _round(self.first_audio),
            "latency": _round(latency),
            "tools": list(self.tools),
            "tool_time": _round(self.tool_time),
            "interrupted": self.interrupted,
        }


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0,
           interrupt_min=0.3):
    defaults = {"min_silence": 0.5, "slow_silence": 1.2, "max_wait": 3.0,
                "interrupt_min": 0.3}
    given = {"min_silence": min_silence, "slow_silence": slow_silence,
             "max_wait": max_wait, "interrupt_min": interrupt_min}
    # Invalid keyword values fall back to the defaults instead of crashing.
    cfg = {k: (float(v) if _setting_ok(k, v) else defaults[k])
           for k, v in given.items()}
    errors = []
    turns = []
    interrupts = []
    end_t = None
    last_t = None

    user_speaking = False
    agent_playing = False
    open_tools = {}       # name -> (start_t, line_no, turn)
    overlap = None        # dict(start, turn, done, floor)
    playing_turn = None   # turn the current agent playback answers

    def deadline(turn):
        if turn.last_final is True:
            txt = turn.final_text
            silence = cfg["min_silence"] if txt[-1:] in (".", "?", "!") else cfg["slow_silence"]
        else:
            silence = cfg["max_wait"]
        silence = min(silence, cfg["max_wait"])
        d = turn.user_end + silence
        if turn.state_t is not None and turn.state_t > d:
            d = turn.state_t
        if turn.floor is not None and turn.floor > d:
            d = turn.floor
        return d

    def fire(t):
        """Resolve a pending reply whose deadline is <= t."""
        if not turns:
            return
        turn = turns[-1]
        if turn.pending:
            d = deadline(turn)
            if t is None or d <= t:
                turn.reply_at = d
                turn.pending = False

    def audio_target():
        """Turn the agent's audio starting now answers: the latest turn the
        user has finished (or the one before, if the user is mid-turn)."""
        if not turns:
            return None
        if turns[-1].user_end is not None:
            return turns[-1]
        if len(turns) >= 2 and turns[-2].user_end is not None:
            return turns[-2]
        return None

    def open_overlap(t):
        nonlocal overlap
        owner = playing_turn if playing_turn is not None else turns[-1]
        overlap = {"start": t, "done": False, "turn": owner.n, "floor": None}

    def add_interrupt(at):
        overlap["done"] = True
        n = overlap["turn"]
        interrupts.append({"at": _round(at), "turn": n})
        for tr in turns:
            if tr.n == n:
                tr.interrupted = True

    def check_overlap(t):
        if (overlap is not None and not overlap["done"] and user_speaking
                and agent_playing):
            at = overlap["start"] + cfg["interrupt_min"]
            if overlap["floor"] is not None and overlap["floor"] > at:
                at = overlap["floor"]
            if t is None or at <= t:
                add_interrupt(at)

    for idx, raw in enumerate(lines, start=1):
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
        code = _validate(ev)
        if code:
            errors.append((idx, code))
            continue
        if end_t is not None:
            errors.append((idx, "after_end"))
            continue
        t = ev["t"]
        if last_t is not None and t < last_t:
            errors.append((idx, "out_of_order"))
            continue
        last_t = t
        typ = ev["type"]

        # Timers that are due before this event takes effect.
        fire(t)
        check_overlap(t)

        if typ == "vad":
            if ev["speaking"]:
                if not user_speaking:
                    user_speaking = True
                    cur = turns[-1] if turns else None
                    if (cur is not None and cur.pending
                            and cur.first_audio is None):
                        cur.pending = False      # resumed: same turn
                        cur.user_end = None
                        cur.floor = None
                    else:
                        if cur is not None and cur.pending:
                            # The agent already answered: new turn.
                            cur.pending = False
                        turns.append(_Turn(len(turns) + 1))
                    if agent_playing:
                        open_overlap(t)
            else:
                if user_speaking:
                    user_speaking = False
                    cur = turns[-1]
                    cur.user_end = t
                    cur.pending = True
        elif typ == "stt":
            if turns:
                cur = turns[-1]
                if ev["final"]:
                    if ev["text"].strip():
                        cur.finals.append(ev["text"].strip())
                    cur.final_text = ev["text"].strip()
                    cur.partial = None
                    cur.last_final = True
                else:
                    cur.partial = ev["text"]
                    cur.last_final = False
                if cur.reply_at is None:
                    cur.state_t = t
                if (ev["final"] and overlap is not None and not overlap["done"]
                        and agent_playing and not _is_backchannel(ev["text"])):
                    add_interrupt(t)
        elif typ == "agent_audio":
            if ev["playing"]:
                if not agent_playing:
                    agent_playing = True
                    playing_turn = audio_target()
                    if (playing_turn is not None
                            and playing_turn.first_audio is None):
                        playing_turn.first_audio = t
                    if user_speaking:
                        open_overlap(t)   # agent started over the user
            else:
                agent_playing = False
                playing_turn = None
                overlap = None
        elif typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                if not turns:
                    errors.append((idx, "stray_tool"))
                elif name in open_tools:
                    errors.append((idx, "bad_tool"))
                else:
                    open_tools[name] = (t, idx, turns[-1])
            else:
                if name not in open_tools:
                    errors.append((idx, "stray_tool"))
                else:
                    st, _, tr = open_tools.pop(name)
                    tr.tools.append(name)
                    tr.tool_time += t - st
        elif typ == "config":
            for k in SETTINGS:
                if k in ev:
                    cfg[k] = float(ev[k])
            # New settings cannot move a decision before this event.
            if turns and turns[-1].pending:
                turns[-1].floor = t
            if overlap is not None and not overlap["done"]:
                overlap["floor"] = t
            fire(t)
            check_overlap(t)
        elif typ == "end":
            end_t = t

        # Information that arrived at t may make a reply due right now.
        fire(t)

    # Close out.
    fire(end_t)          # None -> resolve at deadline regardless
    # Without an end, an overlap is only known to last until the last event.
    check_overlap(end_t if end_t is not None else last_t)
    for name, (st, line_no, tr) in open_tools.items():
        errors.append((line_no, "bad_tool"))

    errors.sort(key=lambda e: e[0])
    interrupts.sort(key=lambda i: i["at"])
    return {
        "turns": [tr.as_dict() for tr in turns],
        "interrupts": interrupts,
        "errors": errors,
        "end": end_t,
    }


def _fmt(v):
    return "-" if v is None else "%.3f" % v


def _pct(sorted_vals, p):
    if not sorted_vals:
        return None
    k = max(1, math.ceil(p / 100.0 * len(sorted_vals)))
    return sorted_vals[k - 1]


def report(result):
    turns = result.get("turns", []) or []
    interrupts = result.get("interrupts", []) or []
    errors = result.get("errors", []) or []
    out = [
        "TURN REPORT",
        "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
        " #  reply_at  latency  tools  int  text",
    ]
    lats = []
    for tr in turns:
        lat = tr.get("latency")
        if lat is not None:
            lats.append(lat)
        line = "%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n"), _fmt(tr.get("reply_at")), _fmt(lat),
            _fmt(tr.get("tool_time") or 0.0),
            "yes" if tr.get("interrupted") else "no",
            " ".join(str(tr.get("text") or "").split()))
        out.append(line.rstrip())
    lats.sort()
    out.append("latency p50: %s  p90: %s  max: %s" % (
        _fmt(_pct(lats, 50)), _fmt(_pct(lats, 90)),
        _fmt(lats[-1] if lats else None)))
    if errors:
        out.append("errors:")
        for line_no, code in errors:
            out.append("  line %d: %s" % (line_no, code))
    return "\n".join(out)
