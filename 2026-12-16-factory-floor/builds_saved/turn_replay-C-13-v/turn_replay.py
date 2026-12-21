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


_EPS = 1e-9                         # tolerance for float ties on times


def _is_num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:           # int too large for a float
        return False


def _ok_setting(v):
    return _is_num(v) and v >= 0


def _r(x):
    return None if x is None else round(x, 6)


def _is_backchannel(text):
    """True when the text is only filler ("yeah", "ok", ...) or has no words at all.

    Words are Unicode word runs, so non-Latin scripts and digits count as real speech.
    """
    words = [w.strip("-'_") for w in re.findall(r"[\w'-]+", text.lower())]
    words = [w for w in words if w]
    if not words:
        return True
    return all(w in _BACKCHANNEL for w in words)


def _looks_finished(text):
    return text.rstrip().endswith((".", "?", "!"))


class _Pending:
    """A user turn whose reply has not been decided yet."""

    def __init__(self, turn):
        self.turn = turn
        self.finals = []
        self.partial = ""
        self.speaking = True
        self.seg_start = None
        self.seg_overlap = 0.0      # closed overlap time (user + agent audible) this segment
        self.overlap_since = None   # start of the overlap running now, if any
        self.barge_turn = None      # turn n talked over in the latest speech segment
        self.barge_at = None        # when that overlap began
        self.deadline = None


_DEFAULTS = {"min_silence": 0.5, "slow_silence": 1.2, "max_wait": 3.0, "interrupt_min": 0.3}


def _iter_lines(lines):
    """Yield log lines from a list/iterable, or from one string holding the whole log."""
    if lines is None:
        return
    if isinstance(lines, bytes):
        lines = lines.decode("utf-8", "replace")
    if isinstance(lines, str):
        lines = lines.splitlines()
    try:
        it = iter(lines)
    except TypeError:
        return
    while True:
        try:
            yield next(it)
        except StopIteration:
            return
        except Exception:           # a broken iterator ends the log, never crashes
            return


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    turns, interrupts, errors = [], [], []
    cfg = {}
    for k, v in (("min_silence", min_silence), ("slow_silence", slow_silence),
                 ("max_wait", max_wait), ("interrupt_min", interrupt_min)):
        if _ok_setting(v):
            cfg[k] = v
        else:                       # bad keyword argument: default used, reported as line 0
            cfg[k] = _DEFAULTS[k]
            errors.append((0, "bad_config"))
    end_t = None
    last_t = None
    pending = None
    decided = []                    # turns whose reply has been decided
    agent_playing = False
    playing_turn = None             # turn dict owning current agent audio
    open_tools = {}                 # name -> (start_t, turn dict)

    def err(ln, code):
        errors.append((ln, code))

    def text_of(p):
        return " ".join(p.finals + ([p.partial] if p.partial else []))

    def compute_deadline(p, now):
        ue = p.turn["user_end"]
        if p.partial or not p.finals:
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

    def overlap_start(now):
        # user speaking and agent audio (for a decided turn) both audible from `now`
        p = pending
        if p is None or not p.speaking or not agent_playing or playing_turn is None:
            return
        if p.overlap_since is None:
            p.overlap_since = now
            if p.barge_turn is None:
                p.barge_turn = playing_turn["n"]
                p.barge_at = now

    def check_duration(now):
        p = pending
        if p is None or p.barge_turn is None:
            return
        total = p.seg_overlap
        if p.overlap_since is not None:
            total += now - p.overlap_since
        if total > 0 and total >= cfg["interrupt_min"] - _EPS:
            add_interrupt(p.barge_turn, p.barge_at)

    def overlap_stop(now):
        p = pending
        if p is not None and p.overlap_since is not None:
            check_duration(now)
            p.seg_overlap += now - p.overlap_since
            p.overlap_since = None

    def fire(now):
        nonlocal pending
        if pending is not None and not pending.speaking and pending.deadline is not None \
                and pending.deadline <= now + _EPS:
            t = pending.turn
            t["reply_at"] = _r(pending.deadline)
            t["text"] = text_of(pending)
            decided.append(t)
            pending = None

    for idx, raw in enumerate(_iter_lines(lines), start=1):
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
                    if k not in _SETTINGS or not _ok_setting(v):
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
            fire(t)                 # a deadline reached at t wins over events at t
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
                    # new speech segment: overlap and talk-over state start fresh
                    pending.seg_start = t
                    pending.seg_overlap = 0.0
                    pending.overlap_since = None
                    pending.barge_turn = None
                    pending.barge_at = None
                    overlap_start(t)
                else:
                    if pending is not None and pending.speaking:
                        overlap_stop(t)
                        pending.speaking = False
                        pending.seg_start = None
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
                        # real words in a segment that talked over the agent
                        if text and pending.barge_turn is not None and not _is_backchannel(text):
                            add_interrupt(pending.barge_turn, pending.barge_at)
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
                        overlap_start(t)
                else:
                    overlap_stop(t)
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
    # The log ends at the `end` event, or at the last accepted event when there is none.
    # A reply whose deadline lies past that point was never decided (reply_at stays None).
    final_t = end_t if end_t is not None else last_t
    if final_t is not None:
        fire(final_t)
        overlap_stop(final_t)
        for name, (st, owner) in list(open_tools.items()):
            owner["tool_time"] = _r(owner["tool_time"] + (final_t - st))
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
            " ".join(str(tr.get("text") or "").split()))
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
