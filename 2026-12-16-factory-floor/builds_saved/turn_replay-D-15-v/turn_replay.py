"""turn_replay: replay a voice agent's JSON Lines event log into per-turn timing.

Standard library only. See SPEC.md for the brief; the decisions this module makes where
the brief is silent are documented in the docstrings below.
"""

import json
import math

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
FINISHED_PUNCT = (".", "?", "!")
BACKCHANNEL = {
    "yeah", "yes", "yep", "yup", "ya", "ok", "okay", "k", "uh", "huh", "uh-huh", "uhhuh",
    "mhm", "mm", "mmm", "hmm", "hm", "right", "sure", "alright", "got", "it", "i", "see",
    "cool", "nice", "oh", "ah", "aha", "great",
}


def _num(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # int too large to convert to float
        return False


def _r(x):
    return None if x is None else round(x, 6)


def is_backchannel(text):
    """True when every word of text is a filler word ("yeah", "ok", "uh huh", ...)."""
    words = []
    for w in text.lower().split():
        w = w.strip(".,!?;:'\"()-")
        if w:
            words.append(w)
    return bool(words) and all(w in BACKCHANNEL for w in words)


class _Turn:
    def __init__(self, n):
        self.n = n
        self.finals = []
        self.partial = None       # latest partial newer than the last final
        self.user_end = None
        self.reply_at = None
        self.first_audio = None
        self.tools = []
        self.tool_time = 0.0
        self.interrupted = False

    def text(self):
        if self.finals:
            return " ".join(self.finals)
        return self.partial or ""

    def as_dict(self):
        lat = None
        if self.first_audio is not None and self.user_end is not None:
            lat = self.first_audio - self.user_end
        return {
            "n": self.n,
            "text": self.text(),
            "reply_at": _r(self.reply_at),
            "user_end": _r(self.user_end),
            "first_audio": _r(self.first_audio),
            "latency": _r(lat),
            "tools": list(self.tools),
            "tool_time": _r(self.tool_time),
            "interrupted": self.interrupted,
        }


def _validate(ev):
    """Return an error code for the event's fields, or None if valid."""
    typ = ev["type"]
    if typ == "vad":
        return None if isinstance(ev.get("speaking"), bool) else "bad_field"
    if typ == "agent_audio":
        return None if isinstance(ev.get("playing"), bool) else "bad_field"
    if typ == "stt":
        if not isinstance(ev.get("text"), str) or not isinstance(ev.get("final"), bool):
            return "bad_field"
        return None
    if typ == "tool":
        name = ev.get("name")
        if not isinstance(name, str) or not name.strip():
            return "bad_field"
        if ev.get("phase") not in ("start", "end"):
            return "bad_field"
        return None
    return None


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    """Replay an event log. Returns {"turns", "interrupts", "errors", "end"}.

    Decisions where the brief is silent:
    - Line numbers are 1-based over the input list, counting blank and comment lines.
    - One error per bad line; a bad line is otherwise ignored. Checks run in the order
      bad_json, bad_t, bad_type, bad_field/bad_config, after_end, out_of_order,
      stray_tool/bad_tool. Equal timestamps are in order.
    - A turn opens at its first non-empty transcript. The reply deadline is counted from
      user_end (the last vad speaking=false since the previous reply; else the transcript's time):
      min_silence if the last final ends in . ? !, slow_silence for an unpunctuated final,
      max_wait when only a partial is held (no final yet in the turn).
      A transcript arriving after its deadline replies at its own time. Speech resuming
      before the deadline cancels it. The deadline fires when it is <= the time of the next
      event; at `end` (or at the last event if there is no `end`) a later deadline leaves
      the turn with reply_at None.
    - Interrupt: user starts speaking while agent audio plays. It counts once per overlap,
      at start + interrupt_min if the overlap lasts that long, or at the time of a final
      non-filler transcript during the overlap, whichever is first. It marks the most
      recently replied turn. Filler finals during an uninterrupted overlap are dropped.
    - first_audio: first agent_audio playing=true after reply_at, given to the latest
      replied turn that has none yet.
    - Tools belong to the latest replied turn at their start; tool_time sums durations.
      A start before any reply, or an end with no open start of that name, is stray_tool;
      a second start of an already-open name is bad_tool. Open tools close at the end time.
    - config: keys must be among the four settings, values finite numbers > 0, and the
      result must keep min_silence <= slow_silence; otherwise bad_config, nothing applied.
    """
    cfg = {"min_silence": min_silence, "slow_silence": slow_silence,
           "max_wait": max_wait, "interrupt_min": interrupt_min}
    if isinstance(lines, str):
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

    st = {
        "speaking": False,
        "playing": False,
        "pending": None,      # _Turn awaiting a reply
        "deadline": None,
        "replied": None,      # latest replied _Turn
        "overlap": None,      # start time of the current barge-in
        "overlap_hit": False,  # interrupt already counted for it
        "overlap_partial": False,
        "open_tools": {},     # name -> (start, turn)
        "last_stop": None,    # time of the last vad speaking=false
    }

    def fire_interrupt(at):
        turn = st["replied"]
        if turn is not None:
            turn.interrupted = True
        interrupts.append({"at": _r(at), "turn": turn.n if turn else None})
        st["overlap_hit"] = True
        st["overlap_partial"] = False

    def advance(t):
        """Fire timers due at or before t, in time order."""
        while True:
            cands = []
            if st["deadline"] is not None and st["deadline"] <= t:
                cands.append((st["deadline"], 0))
            if (st["overlap"] is not None and not st["overlap_hit"]
                    and st["overlap"] + cfg["interrupt_min"] <= t):
                cands.append((st["overlap"] + cfg["interrupt_min"], 1))
            if not cands:
                return
            at, kind = min(cands)
            if kind == 0:
                turn = st["pending"]
                turn.reply_at = at
                st["replied"] = turn
                st["pending"] = None
                st["deadline"] = None
            else:
                fire_interrupt(at)

    def end_overlap():
        if st["overlap"] is not None and not st["overlap_hit"] and st["overlap_partial"]:
            p = st["pending"]
            if p is not None:
                p.partial = None
                if not p.finals:
                    # the turn only held overlap filler: drop it
                    turns.remove(p)
                    st["pending"] = None
                    st["deadline"] = None
        st["overlap"] = None
        st["overlap_hit"] = False
        st["overlap_partial"] = False

    def schedule(t):
        p = st["pending"]
        if p is None or st["speaking"]:
            st["deadline"] = None
            return
        if p.user_end is None:
            p.user_end = t
        if not p.finals:
            wait = cfg["max_wait"]
        elif p.finals[-1].rstrip().endswith(FINISHED_PUNCT):
            wait = cfg["min_silence"]
        else:
            wait = cfg["slow_silence"]
        st["deadline"] = max(p.user_end + wait, t)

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
        code = _validate(ev)
        new_cfg = None
        if code is None and typ == "config":
            new_cfg = dict(cfg)
            for k, v in ev.items():
                if k in ("t", "type"):
                    continue
                if k not in SETTINGS or not _num(v) or v <= 0:
                    code = "bad_config"
                    break
                new_cfg[k] = float(v)
            if code is None and new_cfg["min_silence"] > new_cfg["slow_silence"]:
                code = "bad_config"
        if code is None and end_t is not None:
            code = "after_end"
        if code is None and last_t is not None and t < last_t:
            code = "out_of_order"
        if code is None and typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                if name in st["open_tools"]:
                    code = "bad_tool"
                else:
                    advance(t)  # a reply due before this start owns the tool
                    if st["replied"] is None:
                        code = "stray_tool"
            elif name not in st["open_tools"]:
                code = "stray_tool"
        if code is not None:
            errors.append((idx, code))
            continue

        last_t = t
        advance(t)

        if typ == "config":
            cfg.update(new_cfg)
        elif typ == "vad":
            if ev["speaking"] and not st["speaking"]:
                st["speaking"] = True
                st["deadline"] = None
                if st["playing"] and st["overlap"] is None:
                    st["overlap"] = t
                    st["overlap_hit"] = False
                    st["overlap_partial"] = False
            elif not ev["speaking"] and st["speaking"]:
                st["speaking"] = False
                st["last_stop"] = t
                if st["overlap"] is not None:
                    end_overlap()
                if st["pending"] is not None:
                    st["pending"].user_end = t
                    schedule(t)
        elif typ == "agent_audio":
            if ev["playing"] and not st["playing"]:
                st["playing"] = True
                for turn in reversed(turns):
                    if turn.reply_at is not None:
                        if turn.first_audio is None:
                            turn.first_audio = t
                        break
            elif not ev["playing"] and st["playing"]:
                st["playing"] = False
                if st["overlap"] is not None:
                    end_overlap()
        elif typ == "stt":
            text = ev["text"].strip()
            if text:
                in_overlap = st["overlap"] is not None and not st["overlap_hit"]
                if in_overlap and ev["final"] and is_backchannel(text):
                    pass  # filler while the agent talks: not a turn
                else:
                    if in_overlap and ev["final"]:
                        fire_interrupt(t)
                    p = st["pending"]
                    if p is None:
                        p = _Turn(len(turns) + 1)
                        turns.append(p)
                        ls, rep = st["last_stop"], st["replied"]
                        if (not st["speaking"] and ls is not None
                                and (rep is None or ls > rep.reply_at)):
                            p.user_end = ls
                        st["pending"] = p
                    if ev["final"]:
                        p.finals.append(text)
                        p.partial = None
                    else:
                        p.partial = text
                        if in_overlap:
                            st["overlap_partial"] = True
                    if not st["speaking"]:
                        schedule(t)
        elif typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                st["open_tools"][name] = (t, st["replied"])
                st["replied"].tools.append(name)
            else:
                start, turn = st["open_tools"].pop(name)
                turn.tool_time += t - start
        elif typ == "end":
            end_t = t

    final_t = end_t if end_t is not None else last_t
    if final_t is not None:
        advance(final_t)
        if st["overlap"] is not None:
            end_overlap()
        for name, (start, turn) in list(st["open_tools"].items()):
            turn.tool_time += final_t - start
        st["open_tools"].clear()

    return {
        "turns": [tr.as_dict() for tr in turns],
        "interrupts": interrupts,
        "errors": errors,
        "end": _r(end_t),
    }


def _fmt(x):
    return "-" if x is None else "%.3f" % x


def _pct(vals, p):
    """Nearest-rank percentile of sorted vals."""
    k = max(1, math.ceil(p / 100.0 * len(vals)))
    return vals[k - 1]


def report(result):
    """Render a replay() result as the fixed-width text report (no trailing newline)."""
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
           " #  reply_at  latency  tools  int  text"]
    for tr in turns:
        line = "%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n"), _fmt(tr.get("reply_at")), _fmt(tr.get("latency")),
            _fmt(tr.get("tool_time") or 0.0), "yes" if tr.get("interrupted") else "no",
            tr.get("text") or "")
        out.append(line.rstrip())
    lats = sorted(tr["latency"] for tr in turns if tr.get("latency") is not None)
    if lats:
        out.append("latency p50: %s  p90: %s  max: %s"
                   % (_fmt(_pct(lats, 50)), _fmt(_pct(lats, 90)), _fmt(lats[-1])))
    else:
        out.append("latency p50: -  p90: -  max: -")
    out.append("errors:")
    for ln, code in errors:
        out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
