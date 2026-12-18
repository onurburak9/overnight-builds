"""turn_replay: replay a voice agent's JSON Lines event log, turn by turn.

For each user turn it works out when the agent decided the user had finished
(``reply_at``) and how long the user waited before hearing the agent
(``latency``).  Standard library only.  Never raises on bad log input.
"""

import json
import math

SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
BACKCHANNELS = frozenset(
    "yeah yes yep yup ok okay k uhhuh mhm mm mmm hmm hm right sure "
    "alright oh ah aha cool great nice".split()
)
# Multi-word backchannels; their words only count as backchannel together.
BACKCHANNEL_PHRASES = ("uh huh", "mm hmm", "got it", "i see")
EPS = 1e-9
_PUNCT_STRIP = ".,!?;:'\"-()[]…"


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _r(x):
    return None if x is None else round(x, 6)


def _is_real_speech(text):
    """True when text has at least one word that is not a backchannel."""
    words = [w.strip(_PUNCT_STRIP) for w in str(text).lower().replace("-", " ").split()]
    norm = " %s " % " ".join(w for w in words if w)
    for ph in BACKCHANNEL_PHRASES:
        norm = norm.replace(" %s " % ph, " ")
    return any(w not in BACKCHANNELS for w in norm.split())


def _looks_finished(text):
    # Ignore closing quotes/brackets, e.g. 'He said "stop."' or '(ok?)'.
    return text.rstrip().rstrip("\"')]}\u201d\u2019 ").endswith((".", "?", "!"))


def _valid_fields(ev, typ):
    if typ == "vad":
        return isinstance(ev.get("speaking"), bool)
    if typ == "stt":
        return isinstance(ev.get("text"), str) and isinstance(ev.get("final"), bool)
    if typ == "agent_audio":
        return isinstance(ev.get("playing"), bool)
    if typ == "tool":
        # Wrong field types are bad_field; bad values (empty name, unknown
        # phase) are reported as bad_tool by the tool handler.
        return isinstance(ev.get("name"), str) and isinstance(ev.get("phase"), str)
    return True  # config validated separately, end has no fields


def _parse_config(ev):
    """Return dict of overrides, or None if the config event is invalid."""
    over = {}
    for k, v in ev.items():
        if k in ("t", "type"):
            continue
        if k not in SETTINGS or not _is_num(v) or v <= 0:
            return None
        over[k] = float(v)
    return over


class _Turn(object):
    def __init__(self, n):
        self.n = n
        self.finals = []
        self.partial = None
        self.user_end = None
        self.reply_at = None
        self.first_audio = None
        self.tools = []
        self.tool_time = 0.0
        self.interrupted = False

    @property
    def text(self):
        if self.finals:
            return " ".join(self.finals)
        return self.partial or ""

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


def _as_lines(lines):
    """Normalise the input to an iterable of lines; never raises."""
    if lines is None:
        return []
    if isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        return lines.splitlines()
    try:
        return list(lines)
    except Exception:
        return None


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    cfg = {}
    for k, v in zip(SETTINGS, (min_silence, slow_silence, max_wait, interrupt_min)):
        cfg[k] = float(v) if _is_num(v) and v > 0 else {
            "min_silence": 0.5, "slow_silence": 1.2,
            "max_wait": 3.0, "interrupt_min": 0.3}[k]

    turns = []
    interrupts = []
    errors = []
    end_t = None
    last_t = None

    open_turn = None       # turn the user is in, not yet replied to
    replied_turn = None    # latest turn the agent replied to
    user_speaking = False
    agent_playing = False
    overlap_start = None   # time user and agent audio began to overlap
    barge = None           # current/last user speech segment that began while
                           # the agent was playing: {"counted": bool}
    deadline = None
    open_tools = {}        # name -> (start time, turn)

    def recompute_deadline(now):
        if open_turn is None or user_speaking or open_turn.user_end is None:
            return None
        if open_turn.finals:
            wait = (cfg["min_silence"] if _looks_finished(open_turn.finals[-1])
                    else cfg["slow_silence"])
        else:  # only a partial transcript (or none)
            wait = cfg["max_wait"]
        # A decision is never placed before the event that caused it.
        return max(open_turn.user_end + wait, now)

    def do_interrupt(at):
        # One interrupt per barge-in segment; each separate barge-in counts.
        if barge is None or barge["counted"]:
            return
        barge["counted"] = True
        target = replied_turn
        if target is not None:
            target.interrupted = True
        interrupts.append({"at": _r(at), "turn": target.n if target else None})

    def advance(t):
        """Let time pass up to t: fire a due reply, qualify a long overlap."""
        nonlocal open_turn, replied_turn, deadline, overlap_start
        if deadline is not None and deadline <= t + EPS:
            open_turn.reply_at = deadline
            replied_turn = open_turn
            open_turn = None
            deadline = None
        if overlap_start is not None and t + EPS >= overlap_start + cfg["interrupt_min"]:
            do_interrupt(overlap_start + cfg["interrupt_min"])
            overlap_start = None

    def update_overlap(t):
        nonlocal overlap_start
        if (user_speaking and agent_playing and barge is not None
                and not barge["counted"]):
            if overlap_start is None:
                overlap_start = t
        else:
            overlap_start = None

    seq = _as_lines(lines)
    if seq is None:
        errors.append((1, "bad_json"))
        seq = []

    for idx, raw in enumerate(seq, 1):
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", "replace")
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
            if not isinstance(typ, str) or typ not in TYPES:
                errors.append((idx, "bad_type"))
                continue
            if end_t is not None:
                errors.append((idx, "after_end"))
                continue
            if last_t is not None and t < last_t:
                errors.append((idx, "out_of_order"))
                continue
            if typ == "config":
                over = _parse_config(ev)
                if over is None:
                    errors.append((idx, "bad_config"))
                    continue
            elif not _valid_fields(ev, typ):
                errors.append((idx, "bad_field"))
                continue
            if typ == "tool" and (ev["name"] == "" or ev["phase"] not in ("start", "end")):
                errors.append((idx, "bad_tool"))
                continue

            t = float(t)
            last_t = t
            advance(t)

            if typ == "end":
                end_t = t
                continue

            if typ == "config":
                cfg.update(over)
                if open_turn is not None:
                    deadline = recompute_deadline(t)
                    advance(t)
                continue

            if typ == "vad":
                sp = ev["speaking"]
                if sp and not user_speaking:
                    user_speaking = True
                    deadline = None
                    if open_turn is None:
                        open_turn = _Turn(len(turns) + 1)
                        turns.append(open_turn)
                    barge = {"counted": False} if agent_playing else None
                elif not sp and user_speaking:
                    user_speaking = False
                    if open_turn is not None:
                        open_turn.user_end = t
                        deadline = recompute_deadline(t)
                update_overlap(t)
                continue

            if typ == "agent_audio":
                pl = ev["playing"]
                if pl and not agent_playing:
                    agent_playing = True
                    if (replied_turn is not None and replied_turn.first_audio is None
                            and t + EPS >= replied_turn.reply_at):
                        replied_turn.first_audio = t
                elif not pl and agent_playing:
                    agent_playing = False
                update_overlap(t)
                continue

            if typ == "stt":
                text = ev["text"].strip()
                final = ev["final"]
                # Real words said in a barge-in segment count, even when the
                # transcript arrives after the user (or the agent) stopped.
                if barge is not None and text and _is_real_speech(text):
                    do_interrupt(t)
                    overlap_start = None
                # Transcript belongs to the open turn, or, if none is open,
                # to the latest replied turn (a late final after the reply).
                target = open_turn if open_turn is not None else replied_turn
                if target is not None:
                    if final:
                        if text:
                            target.finals.append(text)
                        target.partial = None
                    elif not target.finals or target is open_turn:
                        target.partial = text
                    if (target is open_turn and not user_speaking
                            and open_turn.user_end is not None):
                        deadline = recompute_deadline(t)
                        advance(t)
                continue

            if typ == "tool":
                name, phase = ev["name"], ev["phase"]
                if phase == "start":
                    if name in open_tools:
                        errors.append((idx, "bad_tool"))
                        continue
                    owner = open_turn or replied_turn
                    if owner is None:
                        errors.append((idx, "stray_tool"))
                        continue
                    open_tools[name] = (t, owner)
                    owner.tools.append(name)
                else:
                    if name not in open_tools:
                        errors.append((idx, "stray_tool"))
                        continue
                    start, owner = open_tools.pop(name)
                    owner.tool_time += t - start
                continue
        except Exception:  # never crash on a messy log
            errors.append((idx, "bad_field"))
            continue

    # End of log.  A reply still pending is not decided: the log (with or
    # without an `end` event) does not cover the time it would fire at.
    stop = end_t if end_t is not None else last_t
    for name, (start, owner) in open_tools.items():
        if stop is not None and stop > start:
            owner.tool_time += stop - start

    return {
        "turns": [tr.as_dict() for tr in turns],
        "interrupts": interrupts,
        "errors": errors,
        "end": _r(end_t),
    }


def _fmt(v, nd=3):
    return "%.*f" % (nd, v) if _is_num(v) else "-"


def _pct(sorted_vals, p):
    k = max(1, int(math.ceil(p / 100.0 * len(sorted_vals))))
    return sorted_vals[k - 1]


def report(result):
    result = result if isinstance(result, dict) else {}
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    out = [
        "TURN REPORT",
        "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
        " #  reply_at  latency  tools  int  text",
    ]
    lats = []
    for tr in turns:
        if not isinstance(tr, dict):
            continue
        lat = tr.get("latency")
        if _is_num(lat):
            lats.append(lat)
        out.append("%2s  %8s  %7s  %5s  %-3s  %s" % (
            "-" if tr.get("n") is None else tr.get("n"),
            _fmt(tr.get("reply_at")),
            _fmt(lat),
            _fmt(tr.get("tool_time") or 0.0),
            "yes" if tr.get("interrupted") else "no",
            " ".join(str(tr.get("text") or "").split()),
        ))
    if lats:
        lats.sort()
        out.append("latency p50: %s  p90: %s  max: %s" % (
            _fmt(_pct(lats, 50)), _fmt(_pct(lats, 90)), _fmt(lats[-1])))
    else:
        out.append("latency p50: -  p90: -  max: -")
    out.append("errors:")
    for e in errors:
        try:
            out.append("  line %s: %s" % (e[0], e[1]))
        except Exception:
            out.append("  line ?: %s" % (e,))
    return "\n".join(out)
