"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

Standard library only.  ``replay`` never raises on bad input; problems are
recorded as ``(line_number, code)`` tuples in ``result["errors"]``.
"""

import json
import math
import re

_SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
_BACKCHANNEL = {
    "yeah", "yea", "yep", "yup", "ok", "okay", "k", "uh", "huh", "uh-huh",
    "mhm", "mm", "mmm", "hmm", "mm-hmm", "right", "sure", "alright",
}
_DEFAULTS = {"min_silence": 0.5, "slow_silence": 1.2, "max_wait": 3.0,
             "interrupt_min": 0.3}


def _is_num(v):
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v))


def _r(v):
    return None if v is None else round(v, 9)


def _is_real_speech(text):
    words = re.findall(r"[a-z0-9'\-]+", (text or "").lower())
    words = [w.strip("-'") for w in words]
    words = [w for w in words if w]
    return any(w not in _BACKCHANNEL for w in words)


def _check_fields(ev):
    typ = ev["type"]
    if typ == "vad":
        return isinstance(ev.get("speaking"), bool)
    if typ == "stt":
        return isinstance(ev.get("text"), str) and isinstance(ev.get("final"), bool)
    if typ == "agent_audio":
        return isinstance(ev.get("playing"), bool)
    if typ == "tool":
        return (isinstance(ev.get("name"), str) and ev["name"] != ""
                and ev.get("phase") in ("start", "end"))
    return True  # config is validated separately (bad_config); end has no fields


def _valid_config(ev):
    new = {}
    for k, v in ev.items():
        if k in ("t", "type"):
            continue
        if k not in _SETTINGS or not _is_num(v) or v <= 0:
            return None
        new[k] = float(v)
    return new


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    if isinstance(lines, str):
        lines = lines.splitlines()
    try:
        lines = list(lines)
    except Exception:
        lines = []

    cfg = {}
    for k, v in zip(_SETTINGS, (min_silence, slow_silence, max_wait, interrupt_min)):
        cfg[k] = float(v) if _is_num(v) and v > 0 else _DEFAULTS[k]

    turns, interrupts, errors = [], [], []
    end_t = None
    last_t = None

    # user / turn-in-progress state
    st = {
        "speaking": False,
        "user_end": None,      # time of last vad false for the open turn
        "finals": [],
        "partial": None,
        "deadline": None,      # endpoint timer
        # agent state
        "playing": False,
        "play_interrupted": False,
        "spoke_in_play": False,
        "overlap_start": None,
        "int_deadline": None,  # interrupt timer
        "open_tools": {},      # name -> (start_t, turn dict, line)
        "pend": None,          # turn dict being built for the pending turn
    }

    def text_now():
        if st["finals"]:
            return " ".join(st["finals"]).strip()
        return (st["partial"] or "").strip()

    def pending():
        """The pending turn's dict if the user has stopped and we have words."""
        if st["user_end"] is None or st["speaking"] or not text_now():
            return None
        if st["pend"] is None:
            st["pend"] = {"tools": [], "tool_time": 0.0, "first_audio": None}
        return st["pend"]

    def rearm(now):
        """(Re)compute the endpoint timer for a silent user with a pending turn."""
        if st["speaking"] or st["user_end"] is None:
            st["deadline"] = None
            return
        if st["finals"]:
            last = st["finals"][-1].rstrip()
            delay = cfg["min_silence"] if last.endswith((".", "?", "!")) else cfg["slow_silence"]
        else:
            delay = cfg["max_wait"]
        st["deadline"] = max(st["user_end"] + delay, now)

    def commit(at):
        st["deadline"] = None
        text = text_now()
        if not text:
            return  # nothing heard yet; keep waiting for a transcript
        # Reuse the pending dict (open tools may point at it).
        turn = st["pend"] if st["pend"] is not None else {}
        tools = turn.get("tools", [])
        tool_time = turn.get("tool_time", 0.0)
        fa = turn.get("first_audio")
        turn.clear()
        turn.update({
            "n": len(turns) + 1, "text": text, "reply_at": _r(at),
            "user_end": _r(st["user_end"]), "first_audio": _r(fa),
            "latency": None if fa is None else _r(fa - st["user_end"]),
            "tools": tools, "tool_time": tool_time, "interrupted": False,
        })
        turns.append(turn)
        st["pend"] = None
        st["user_end"] = None
        st["finals"] = []
        st["partial"] = None

    def fire_interrupt(at):
        st["int_deadline"] = None
        if st["play_interrupted"]:
            return
        st["play_interrupted"] = True
        n = turns[-1]["n"] if turns else None
        if turns:
            turns[-1]["interrupted"] = True
        interrupts.append({"at": _r(at), "turn": n})

    def advance(now):
        """Fire timers due at or before ``now`` in time order (now=None: all)."""
        while True:
            due = []
            if st["deadline"] is not None and (now is None or st["deadline"] <= now):
                due.append((st["deadline"], 0))
            if st["int_deadline"] is not None and (now is None or st["int_deadline"] <= now):
                due.append((st["int_deadline"], 1))
            if not due:
                return
            at, kind = min(due)
            if kind == 0:
                commit(at)
            else:
                fire_interrupt(at)

    def update_overlap(now):
        both = st["speaking"] and st["playing"]
        if both and st["overlap_start"] is None:
            st["overlap_start"] = now
            st["spoke_in_play"] = True
            if not st["play_interrupted"]:
                st["int_deadline"] = now + cfg["interrupt_min"]
        elif not both and st["overlap_start"] is not None:
            st["overlap_start"] = None
            st["int_deadline"] = None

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
        if not isinstance(ev, dict):
            errors.append((idx, "bad_json"))
            continue
        t = ev.get("t")
        if not _is_num(t) or t < 0:
            errors.append((idx, "bad_t"))
            continue
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in _TYPES:
            errors.append((idx, "bad_type"))
            continue
        if not _check_fields(ev):
            errors.append((idx, "bad_field"))
            continue
        if end_t is not None:
            errors.append((idx, "after_end"))
            continue
        if last_t is not None and t < last_t:
            errors.append((idx, "out_of_order"))
            continue
        t = float(t)

        if typ == "config":
            last_t = t  # a well-timed event moves the clock even if rejected
            advance(t)
            new = _valid_config(ev)
            if new is None:
                errors.append((idx, "bad_config"))
                continue
            cfg.update(new)
            if st["deadline"] is not None:
                rearm(t)
            if st["int_deadline"] is not None and st["overlap_start"] is not None:
                st["int_deadline"] = max(st["overlap_start"] + cfg["interrupt_min"], t)
            continue

        if typ == "tool":
            name, phase = ev["name"], ev["phase"]
            last_t = t  # a well-timed event moves the clock even if rejected
            advance(t)  # time has reached t; a pending turn may commit first
            target = pending() if phase == "start" else None
            if target is None and turns:
                target = turns[-1]
            if phase == "start" and (target is None or name in st["open_tools"]):
                errors.append((idx, "bad_tool"))
                continue
            if phase == "end" and name not in st["open_tools"]:
                errors.append((idx, "stray_tool"))
                continue
            if phase == "start":
                target["tools"].append(name)
                st["open_tools"][name] = (t, target, idx)
            else:
                start, turn, _ = st["open_tools"].pop(name)
                turn["tool_time"] = _r(turn["tool_time"] + (t - start))
            continue

        last_t = t
        advance(t)

        if typ == "end":
            end_t = t
            continue

        if typ == "vad":
            if ev["speaking"] and not st["speaking"]:
                st["speaking"] = True
                st["deadline"] = None
                if st["pend"] is not None:
                    st["pend"]["first_audio"] = None  # user resumed; turn goes on
            elif not ev["speaking"] and st["speaking"]:
                st["speaking"] = False
                st["user_end"] = t
                rearm(t)
            update_overlap(t)

        elif typ == "stt":
            text = ev["text"]
            if ev["final"]:
                if text.strip():
                    st["finals"].append(text.strip())
                st["partial"] = None
            else:
                st["partial"] = text
            # Real speech during playback interrupts.  Without VAD overlap we
            # only trust it when no turn is waiting for its own transcript.
            if (st["playing"] and not st["play_interrupted"]
                    and (st["spoke_in_play"] or st["user_end"] is None)
                    and _is_real_speech(text)):
                fire_interrupt(t)
            if not st["speaking"] and st["user_end"] is not None:
                rearm(t)

        elif typ == "agent_audio":
            if ev["playing"] and not st["playing"]:
                st["playing"] = True
                st["play_interrupted"] = False
                st["spoke_in_play"] = False
                pend = pending()
                if pend is not None:
                    if pend["first_audio"] is None:
                        pend["first_audio"] = t
                elif turns and turns[-1]["first_audio"] is None and t >= turns[-1]["reply_at"]:
                    turn = turns[-1]
                    turn["first_audio"] = _r(t)
                    turn["latency"] = _r(t - turn["user_end"])
            elif not ev["playing"] and st["playing"]:
                st["playing"] = False
            update_overlap(t)

    # At end of input (end event or cut-off) a pending turn still commits at
    # its computed endpoint.  A pending interrupt timer is dropped: the log
    # never showed the overlap lasting interrupt_min.
    st["int_deadline"] = None
    advance(None)
    # Tools never closed are bad tool lines (reported at their start line).
    for _start, _turn, line in st["open_tools"].values():
        errors.append((line, "bad_tool"))
    errors.sort(key=lambda e: e[0])

    return {"turns": turns, "interrupts": interrupts, "errors": errors, "end": end_t}


def _pct(sorted_vals, p):
    k = max(0, math.ceil(p / 100.0 * len(sorted_vals)) - 1)
    return sorted_vals[k]


def _f(v):
    return "-" if v is None else "%.3f" % v


def report(result):
    result = result or {}
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
           " #  reply_at  latency  tools  int  text"]
    lats = []
    for tr in turns:
        lat = tr.get("latency")
        if lat is not None:
            lats.append(lat)
        out.append("%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n"), _f(tr.get("reply_at")), _f(lat),
            _f(tr.get("tool_time") or 0.0),
            "yes" if tr.get("interrupted") else "no", tr.get("text") or ""))
    if lats:
        lats.sort()
        out.append("latency p50: %s  p90: %s  max: %s"
                   % (_f(_pct(lats, 50)), _f(_pct(lats, 90)), _f(lats[-1])))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
