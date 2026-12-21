"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

Decisions taken where the brief is silent (see README-style notes below):

* Line numbers are 1-based and count every line, blank and comment lines included.
* Checks per line, first failure wins: bad_json (not JSON or not an object),
  after_end (any event after the first ``end``), bad_t (missing, non-number, bool,
  NaN/inf or negative), bad_type (unknown type), bad_field / bad_config /
  stray_tool / bad_tool (type-specific), out_of_order (t lower than the last
  accepted event's t; equal times are fine). Rejected lines change no state.
* A turn starts when the user starts speaking (vad speaking=true) and no turn is
  waiting for a reply. Speech that resumes before the reply joins the same turn.
* ``user_end`` is the time of the turn's last vad speaking=false.
* Wait after ``user_end``: ``min_silence`` if the turn has a final transcript and
  the last one ends in . ? or !; ``slow_silence`` if it has a final that does not;
  ``max_wait`` if it has only partials or no transcript. The wait is recomputed as
  transcripts and config arrive, and the reply is never earlier than the latest
  transcript of the turn. The reply fires at ``user_end + wait`` once an
  event (or ``end``) at or after that time is seen while the user is silent; a
  deadline never observed to pass leaves ``reply_at`` None.
* Turn text: finals joined by a space; with no final, the latest partial; else "".
* ``first_audio``: first agent_audio playing=true at or after ``reply_at``,
  including a playing=true while audio is already playing.
* Interrupt: user starts speaking while agent audio plays. It counts once, with
  ``at`` = the time the user started, if the overlap (user speaking and agent
  playing) lasts ``interrupt_min`` seconds or more, or if a final transcript that
  is not just a backchannel ("yeah", "ok", ...) arrives before that turn's reply.
  ``turn`` is the turn whose reply audio was playing; that turn gets
  ``interrupted=True``. Audio with no replied turn yields ``turn: None``.
* Tools belong to the latest turn. ``tools`` lists names in start order;
  ``tool_time`` sums end-start. A tool still open at ``end`` is closed at ``end``.
  stray_tool: tool event before any turn, or an end with no open start of that
  name. bad_tool: a start for a name that is already open.
* config: may set any of the four settings as top-level fields; each must be a
  finite number > 0, else the whole event is rejected as bad_config. No ordering
  between the settings is enforced. Other fields ignored. replay() arguments
  get the same check and raise ValueError if bad (caller error, not log data).
* Late transcripts: an stt with no turn waiting for a reply is added to the
  latest turn's text (its reply time stays as it was); an stt before any turn
  (vad lost) starts turn 1.
* Time comparisons use a 1e-9 tolerance so float sums like 2.2 + 1.2 do not
  miss an event logged exactly at the deadline.
* With no ``end``, open tools are counted up to the last accepted event.
* report(): the example's column widths are minimums; columns widen for wide
  values. Non-printable characters in text become spaces.
"""

import json
import math

_SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
_BACKCHANNEL = {
    "yeah", "yea", "yes", "yep", "yup", "ok", "okay", "k", "uh", "huh", "uh-huh",
    "uhhuh", "mhm", "mm", "mmhm", "mm-hmm", "hmm", "hm", "right", "sure", "ah",
    "oh", "um", "uhm",
}


_EPS = 1e-9


def _is_num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except (OverflowError, ValueError):
        return False  # int too large for a float


def _is_backchannel(text):
    words = []
    for w in text.lower().split():
        w = w.strip(".,!?;:'\"()[]-…")
        if w:
            words.append(w)
    return all(w in _BACKCHANNEL for w in words)


def _r(x):
    return None if x is None else round(x, 9)


class _Turn:
    def __init__(self, n):
        self.n = n
        self.finals = []
        self.partial = None
        self.stt_t = None
        self.reply_at = None
        self.user_end = None
        self.first_audio = None
        self.tools = []
        self.tool_time = 0.0
        self.interrupted = False

    def text(self):
        if self.finals:
            return " ".join(self.finals)
        return self.partial or ""

    def as_dict(self):
        latency = None
        if self.first_audio is not None and self.user_end is not None:
            latency = _r(self.first_audio - self.user_end)
        return {
            "n": self.n,
            "text": self.text(),
            "reply_at": _r(self.reply_at),
            "user_end": _r(self.user_end),
            "first_audio": _r(self.first_audio),
            "latency": latency,
            "tools": list(self.tools),
            "tool_time": _r(self.tool_time),
            "interrupted": self.interrupted,
        }


def _iter_lines(lines):
    if isinstance(lines, str):
        lines = lines.split("\n")  # not splitlines(): keep U+2028 etc. inside a line
    elif isinstance(lines, bytes):
        lines = lines.split(b"\n")
    try:
        for item in lines:
            yield item
    except TypeError:
        return


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
    for name, v in (("min_silence", min_silence), ("slow_silence", slow_silence),
                    ("max_wait", max_wait), ("interrupt_min", interrupt_min)):
        if not _is_num(v) or v <= 0:
            raise ValueError("%s must be a finite number > 0, got %r" % (name, v))
    cfg = {
        "min_silence": min_silence,
        "slow_silence": slow_silence,
        "max_wait": max_wait,
        "interrupt_min": interrupt_min,
    }
    turns = []
    interrupts = []
    errors = []
    end_t = None
    last_t = None

    st = {
        "speaking": False,
        "playing": False,
        "audio_turn": None,   # turn whose reply audio is playing
        "pending": None,      # turn awaiting reply
        "overlap_start": None,
        "barge": None,        # dict(at, turn, counted, user_turn)
        "tools_open": {},     # name -> (turn, start)
    }

    def wait_for(turn):
        if turn.finals:
            if turn.finals[-1].rstrip().endswith((".", "?", "!")):
                return cfg["min_silence"]
            return cfg["slow_silence"]
        return cfg["max_wait"]

    def advance(t):
        """Let time pass up to t: fire a due reply, check barge-in overlap."""
        p = st["pending"]
        if p is not None and not st["speaking"] and p.user_end is not None:
            due = p.user_end + wait_for(p)
            if p.stt_t is not None and p.stt_t > due:
                due = p.stt_t  # cannot decide before the transcript arrived
            if due <= t + _EPS:
                p.reply_at = due
                st["pending"] = None
                b = st["barge"]
                if b is not None and b["user_turn"] is p:
                    st["barge"] = None
        check_overlap(t)

    def count_barge():
        b = st["barge"]
        if b is None or b["counted"]:
            return
        b["counted"] = True
        tn = b["turn"]
        interrupts.append({"at": _r(b["at"]), "turn": tn.n if tn is not None else None})
        if tn is not None:
            tn.interrupted = True

    def check_overlap(t):
        os_ = st["overlap_start"]
        if os_ is not None and st["barge"] is not None:
            if t - os_ >= cfg["interrupt_min"] - _EPS:
                count_barge()

    def current_turn():
        return turns[-1] if turns else None

    for idx, raw in enumerate(_iter_lines(lines), start=1):
        if isinstance(raw, bytes):
            try:
                raw = raw.decode("utf-8")
            except UnicodeDecodeError:
                errors.append((idx, "bad_json"))
                continue
        if not isinstance(raw, str):
            errors.append((idx, "bad_json"))
            continue
        s = raw.lstrip("\ufeff").strip()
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
        if end_t is not None:
            errors.append((idx, "after_end"))
            continue
        t = ev.get("t")
        if not _is_num(t) or t < 0:
            errors.append((idx, "bad_t"))
            continue
        typ = ev.get("type")
        if not isinstance(typ, str) or typ not in _TYPES:
            errors.append((idx, "bad_type"))
            continue

        # type-specific validation (no state change yet)
        code = None
        if typ == "vad":
            if not isinstance(ev.get("speaking"), bool):
                code = "bad_field"
        elif typ == "stt":
            if not isinstance(ev.get("text"), str) or not isinstance(ev.get("final"), bool):
                code = "bad_field"
        elif typ == "agent_audio":
            if not isinstance(ev.get("playing"), bool):
                code = "bad_field"
        elif typ == "tool":
            name, phase = ev.get("name"), ev.get("phase")
            if not isinstance(name, str) or not name or phase not in ("start", "end"):
                code = "bad_field"
            elif phase == "start":
                if not turns:
                    code = "stray_tool"
                elif name in st["tools_open"]:
                    code = "bad_tool"
            elif name not in st["tools_open"]:
                code = "stray_tool"
        elif typ == "config":
            new = dict(cfg)
            for k in _SETTINGS:
                if k in ev:
                    v = ev[k]
                    if not _is_num(v) or v <= 0:
                        code = "bad_config"
                        break
                    new[k] = v
        if code is not None:
            errors.append((idx, code))
            continue
        if last_t is not None and t < last_t:
            errors.append((idx, "out_of_order"))
            continue
        last_t = t

        advance(t)

        if typ == "vad":
            sp = ev["speaking"]
            if sp and not st["speaking"]:
                st["speaking"] = True
                if st["pending"] is None:
                    turn = _Turn(len(turns) + 1)
                    turns.append(turn)
                    st["pending"] = turn
                if st["playing"] and st["barge"] is None:
                    st["barge"] = {"at": t, "turn": st["audio_turn"], "counted": False,
                                   "user_turn": st["pending"]}
                if st["playing"]:
                    st["overlap_start"] = t
            elif not sp and st["speaking"]:
                st["speaking"] = False
                if st["pending"] is not None:
                    st["pending"].user_end = t
                st["overlap_start"] = None
        elif typ == "stt":
            p = st["pending"]
            if p is None and not turns:
                # transcript with no vad before it: it still is a user turn
                p = _Turn(1)
                turns.append(p)
                st["pending"] = p
            if p is None:
                # late transcript for a turn already replied to: keep the words,
                # the reply time is settled
                lt = turns[-1]
                txt = ev["text"].strip()
                if ev["final"]:
                    if txt:
                        lt.finals.append(txt)
                    lt.partial = None
                elif not lt.finals:
                    lt.partial = txt
            else:
                p.stt_t = t
                if ev["final"]:
                    txt = ev["text"].strip()
                    if txt:
                        p.finals.append(txt)
                    p.partial = None
                    b = st["barge"]
                    if b is not None and b["user_turn"] is p and txt and not _is_backchannel(txt):
                        count_barge()
                else:
                    p.partial = ev["text"].strip()
        elif typ == "agent_audio":
            pl = ev["playing"]
            if pl:
                # every playing=true counts for first_audio, even if audio was
                # already playing (greeting never stopped, duplicate starts)
                replied = [x for x in turns if x.reply_at is not None]
                at = replied[-1] if replied else None
                if at is not None and at.first_audio is None and t >= at.reply_at - _EPS:
                    at.first_audio = t
                    st["audio_turn"] = at
                if not st["playing"]:
                    st["playing"] = True
                    st["audio_turn"] = at
                    if st["speaking"]:
                        st["overlap_start"] = t
            elif not pl and st["playing"]:
                st["playing"] = False
                st["overlap_start"] = None
        elif typ == "tool":
            name = ev["name"]
            if ev["phase"] == "start":
                turn = current_turn()
                turn.tools.append(name)
                st["tools_open"][name] = (turn, t)
            else:
                turn, start = st["tools_open"].pop(name)
                turn.tool_time += t - start
        elif typ == "config":
            for k in _SETTINGS:
                if k in ev:
                    cfg[k] = ev[k]
        elif typ == "end":
            end_t = t
            for name, (turn, start) in list(st["tools_open"].items()):
                turn.tool_time += t - start
            st["tools_open"].clear()

    if end_t is None and last_t is not None:
        # log stopped with no end: count open tools up to the last event seen
        for name, (turn, start) in st["tools_open"].items():
            turn.tool_time += last_t - start

    return {
        "turns": [x.as_dict() for x in turns],
        "interrupts": interrupts,
        "errors": errors,
        "end": _r(end_t),
    }


def _cell(v):
    if v is None:
        return "-"
    try:
        return "%.3f" % v
    except TypeError:
        return str(v)


def _clean(text):
    # one report row per turn: no raw newlines or other control characters
    return "".join(ch if ch.isprintable() else " " for ch in str(text))


def _pct(values, p):
    vals = sorted(values)
    k = max(1, math.ceil(p / 100.0 * len(vals)))
    return vals[k - 1]


def report(result):
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    out = [
        "TURN REPORT",
        "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
    ]
    rows = []
    lats = []
    for tr in turns:
        lat = tr.get("latency")
        if isinstance(lat, (int, float)) and not isinstance(lat, bool):
            lats.append(lat)
        rows.append((str(tr.get("n", "")), _cell(tr.get("reply_at")), _cell(lat),
                     _cell(tr.get("tool_time")),
                     "yes" if tr.get("interrupted") else "no",
                     _clean(tr.get("text") or "")))
    # the example's widths are minimums; widen a column (and its header) so
    # wide values never shift the columns to their right
    heads = ("#", "reply_at", "latency", "tools", "int")
    widths = [2, 8, 7, 5, 3]
    for r in rows:
        for i in range(5):
            widths[i] = max(widths[i], len(r[i]))
    out.append("  ".join([heads[i].rjust(widths[i]) for i in range(4)]
                         + [heads[4].ljust(widths[4]), "text"]))
    for r in rows:
        line = "  ".join([r[i].rjust(widths[i]) for i in range(4)]
                         + [r[4].ljust(widths[4]), r[5]])
        out.append(line.rstrip())
    if lats:
        out.append("latency p50: %.3f  p90: %.3f  max: %.3f"
                   % (_pct(lats, 50), _pct(lats, 90), max(lats)))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for ln, code in errors:
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
