"""turn_replay: replay a voice agent's JSON Lines event log into per-turn timing.

Standard library only. See SPEC.md for the brief; decisions taken where the
brief is silent are documented inline.
"""

import json
import math
import re

_SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
_BACKCHANNEL = {
    "yeah", "yes", "yep", "yup", "ok", "okay", "k", "uh-huh", "uh", "huh",
    "mhm", "mm", "mmm", "hmm", "um", "right", "sure", "alright", "cool",
}


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _r(x):
    return None if x is None else round(x, 6)


def _is_backchannel(text):
    words = [w for w in re.split(r"[^a-z\-']+", text.lower()) if w.strip("-'")]
    if not words:
        return True
    return all(w.strip("-'") in _BACKCHANNEL for w in words)


def _looks_finished(text):
    return text.rstrip().endswith((".", "?", "!"))


class _Pending:
    """A user turn whose reply has not been decided yet."""

    def __init__(self, turn):
        self.turn = turn
        self.finals = []
        self.partial = ""
        self.speaking = True
        self.deadline = None


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    cfg = {"min_silence": min_silence, "slow_silence": slow_silence,
           "max_wait": max_wait, "interrupt_min": interrupt_min}
    turns, interrupts, errors = [], [], []
    end_t = None
    last_t = None
    pending = None
    decided = []                    # turns whose reply has been decided
    agent_playing = False
    playing_turn = None             # turn dict owning current agent audio
    open_tools = {}                 # name -> (start_t, turn dict)
    # Talk-over tracking. An overlap is a stretch where the user is speaking
    # while agent audio (owned by a decided turn) is playing.
    ov_start = None                 # start time of the overlap in progress
    ov_turn = None                  # turn n being talked over in that overlap
    seg_overlap = None              # (turn n, at) of the first overlap in the most
                                    # recent user speech segment, or None

    def err(ln, code):
        errors.append((ln, code))

    def text_of(p):
        if p.finals:
            return " ".join(p.finals)
        return p.partial

    def compute_deadline(p, now):
        ue = p.turn["user_end"]
        if not p.finals:
            # only a partial transcript (or none): wait up to max_wait
            delay = cfg["max_wait"]
        elif _looks_finished(p.finals[-1]):
            delay = cfg["min_silence"]
        else:
            delay = cfg["slow_silence"]
        p.deadline = max(ue + delay, now)

    def add_interrupt(turn_n, at):
        t = turns[turn_n - 1]
        if t["interrupted"]:
            return
        t["interrupted"] = True
        interrupts.append({"at": at, "turn": turn_n})

    def check_duration(now):
        # the user has talked over the agent for long enough
        if ov_start is not None and now - ov_start >= cfg["interrupt_min"] - 1e-9:
            add_interrupt(ov_turn, ov_start)

    def user_speaking():
        return pending is not None and pending.speaking

    def open_overlap(now):
        nonlocal ov_start, ov_turn, seg_overlap
        if ov_start is None and agent_playing and playing_turn is not None \
                and user_speaking():
            ov_start, ov_turn = now, playing_turn["n"]
            if seg_overlap is None:
                seg_overlap = (ov_turn, now)

    def close_overlap(now):
        nonlocal ov_start, ov_turn
        check_duration(now)
        ov_start = ov_turn = None

    def check_real_words(text):
        # something real said over the agent (final transcript of the most
        # recent speech segment, which overlapped agent audio)
        if text and seg_overlap is not None and not _is_backchannel(text):
            add_interrupt(seg_overlap[0], seg_overlap[1])

    def fire(now):
        nonlocal pending
        if pending is not None and not pending.speaking and pending.deadline is not None \
                and pending.deadline <= now:
            t = pending.turn
            t["reply_at"] = _r(pending.deadline)
            t["text"] = text_of(pending)
            decided.append(t)
            pending = None

    for idx, raw in enumerate(lines if lines is not None else [], start=1):
        try:
            if not isinstance(raw, str):
                err(idx, "bad_json")
                continue
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            try:
                ev = json.loads(s)
            except (ValueError, RecursionError):
                err(idx, "bad_json")
                continue
            if not isinstance(ev, dict):
                err(idx, "bad_json")
                continue
            t = ev.get("t")
            if not _is_num(t) or t < 0:
                err(idx, "bad_t")
                continue
            typ = ev.get("type")
            if not isinstance(typ, str) or typ not in _TYPES:
                err(idx, "bad_type")
                continue
            if end_t is not None:
                err(idx, "after_end")
                continue
            if last_t is not None and t < last_t:
                err(idx, "out_of_order")
                continue

            # field validation (event ignored entirely when invalid)
            if typ == "vad":
                if not isinstance(ev.get("speaking"), bool):
                    err(idx, "bad_field")
                    continue
            elif typ == "stt":
                if not isinstance(ev.get("text"), str) or not isinstance(ev.get("final"), bool):
                    err(idx, "bad_field")
                    continue
            elif typ == "agent_audio":
                if not isinstance(ev.get("playing"), bool):
                    err(idx, "bad_field")
                    continue
            elif typ == "tool":
                name, phase = ev.get("name"), ev.get("phase")
                if not isinstance(name, str) or not name or phase not in ("start", "end"):
                    err(idx, "bad_tool")
                    continue
            elif typ == "config":
                ok = True
                for k, v in ev.items():
                    if k in ("t", "type"):
                        continue
                    if k not in _SETTINGS or not _is_num(v) or v <= 0:
                        ok = False
                        break
                if not ok:
                    err(idx, "bad_config")
                    continue

            if typ == "tool":
                name, phase = ev["name"], ev["phase"]
                if phase == "start":
                    if name in open_tools or not turns:
                        err(idx, "stray_tool")
                        continue
                elif name not in open_tools:
                    err(idx, "stray_tool")
                    continue

            # event accepted
            last_t = t
            fire(t)
            check_duration(t)

            if typ == "vad":
                if ev["speaking"]:
                    if pending is None:
                        n = len(turns) + 1
                        turn = {"n": n, "text": "", "reply_at": None, "user_end": None,
                                "first_audio": None, "latency": None, "tools": [],
                                "tool_time": 0.0, "interrupted": False}
                        turns.append(turn)
                        pending = _Pending(turn)
                    elif not pending.speaking:
                        pending.speaking = True
                        pending.deadline = None
                        pending.turn["user_end"] = None
                    else:
                        continue  # already speaking
                    seg_overlap = None      # new speech segment
                    open_overlap(t)
                else:
                    if pending is not None and pending.speaking:
                        close_overlap(t)
                        pending.speaking = False
                        pending.turn["user_end"] = t
                        compute_deadline(pending, t)
                        fire(t)
            elif typ == "stt":
                text = ev["text"].strip()
                if pending is not None:
                    if ev["final"]:
                        if text:
                            pending.finals.append(text)
                        pending.partial = ""
                        check_real_words(text)
                    else:
                        pending.partial = text
                    pending.turn["text"] = text_of(pending)
                    if not pending.speaking:
                        compute_deadline(pending, t)
                        fire(t)
                elif ev["final"] and text and decided:
                    # late final for an already-decided turn: text only
                    last = decided[-1]
                    last["text"] = (last["text"] + " " + text).strip()
                    check_real_words(text)
            elif typ == "agent_audio":
                if ev["playing"]:
                    if not agent_playing:
                        agent_playing = True
                        if decided:
                            playing_turn = decided[-1]
                            if playing_turn["first_audio"] is None:
                                playing_turn["first_audio"] = t
                                if playing_turn["user_end"] is not None:
                                    playing_turn["latency"] = _r(t - playing_turn["user_end"])
                        else:
                            playing_turn = None
                        open_overlap(t)
                else:
                    close_overlap(t)
                    agent_playing = False
                    playing_turn = None
            elif typ == "tool":
                name = ev["name"]
                if ev["phase"] == "start":
                    owner = decided[-1] if decided else turns[-1]
                    owner["tools"].append(name)
                    open_tools[name] = (t, owner)
                else:
                    st, owner = open_tools.pop(name)
                    owner["tool_time"] = _r(owner["tool_time"] + (t - st))
            elif typ == "config":
                for k in _SETTINGS:
                    if k in ev:
                        cfg[k] = ev[k]
            elif typ == "end":
                end_t = t
        except Exception:  # never crash on a single line
            err(idx, "bad_field")

    # end of log
    final_t = end_t if end_t is not None else last_t
    if final_t is not None:
        check_duration(final_t)
        for name, (st, owner) in list(open_tools.items()):
            owner["tool_time"] = _r(owner["tool_time"] + (final_t - st))
    if pending is not None and not pending.speaking and pending.deadline is not None:
        if end_t is None or pending.deadline <= end_t:
            fire(pending.deadline)
    if pending is not None:
        pending.turn["text"] = text_of(pending)

    for tr in turns:
        tr["tool_time"] = _r(float(tr["tool_time"]))
    interrupts.sort(key=lambda i: i["at"])
    return {"turns": turns, "interrupts": interrupts, "errors": errors, "end": end_t}


def _f(x):
    return "-" if x is None else "%.3f" % x


def _pct(sorted_vals, q):
    k = max(1, math.ceil(q * len(sorted_vals)))
    return sorted_vals[k - 1]


def report(result):
    result = result or {}
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
           " #  reply_at  latency  tools  int  text"]
    for tr in turns:
        line = "%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n"), _f(tr.get("reply_at")), _f(tr.get("latency")),
            _f(tr.get("tool_time")), "yes" if tr.get("interrupted") else "no",
            tr.get("text") or "")
        out.append(line.rstrip())
    lats = sorted(tr["latency"] for tr in turns if tr.get("latency") is not None)
    if lats:
        out.append("latency p50: %s  p90: %s  max: %s"
                   % (_f(_pct(lats, 0.5)), _f(_pct(lats, 0.9)), _f(lats[-1])))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out) + "\n"
