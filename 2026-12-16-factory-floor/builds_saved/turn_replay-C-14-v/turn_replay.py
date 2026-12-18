"""turn_replay: replay a voice agent's JSON Lines event log turn by turn.

For every user turn it works out when the agent decided the user had finished
(``reply_at``), when the agent's audio started (``first_audio``) and the
latency the user experienced (``first_audio - user_end``).  Standard library
only; never raises on bad input.

Decisions taken where the brief is silent (see the module tests):

* Line numbers are 1-based and count every line, blank and comment lines too.
  A leading UTF-8 BOM on a line is ignored.
* Invalid keyword settings (not a finite number >= 0) raise ``ValueError``;
  that is a caller error, not a log error.
* Checks on a line run in this order and the first failure is recorded:
  ``bad_json`` (not JSON / not an object), ``bad_t`` (missing, not a finite
  number >= 0 representable as a float, or a bool), ``bad_type`` (missing or unknown type),
  ``bad_field`` (a required field missing or of the wrong type),
  ``bad_tool`` (phase not "start"/"end"), ``bad_config`` (unknown key or bad
  value), ``after_end`` (any event after the first ``end``), ``out_of_order``
  (``t`` smaller than the last accepted event's ``t``; equal is fine), then
  ``stray_tool`` (an end with no open start of that name) and ``bad_tool``
  (a start of a tool name that is already running).  Bad lines are skipped.
* A turn opens when the user starts speaking with no turn open.  When the
  user stops, the reply deadline is ``user_end`` plus ``min_silence`` if the
  turn's last final transcript ends in ``.``, ``?`` or ``!``,
  ``slow_silence`` if it has a final that does not, and ``max_wait`` if it
  only has partials (or no transcript).  A transcript arriving after the user
  stopped recomputes the deadline; if the new deadline has already passed,
  the agent replies at that transcript's time.  Speech before the deadline
  continues the same turn.  A deadline later than the last event of the log
  (``end`` included) never fires: ``reply_at`` stays ``None``, since the
  session was over before the agent would have replied.  A ``config``
  change recomputes a pending deadline.
* Turn text is the turn's non-empty final transcripts joined by a space, or
  its last partial if it has none.  A transcript arriving while no turn is
  open and the user is silent belongs to the latest turn (a late final after
  a ``max_wait`` reply); it changes that turn's text only, not its timing.
* ``first_audio`` is the first ``agent_audio`` start after a turn's reply,
  before the next turn's reply.
* Tools count toward the newest turn at the time they start; tools started
  before any turn belong to no turn and are not reported.  A tool still
  running at ``end`` counts up to ``end``; with no ``end`` it adds no time.
* An overlap starts when the user is speaking and agent audio is playing,
  whichever began first, and lasts until either stops.  An interrupt is
  counted at most once per overlap: either the overlap lasts
  ``interrupt_min`` seconds (``at`` = overlap start + ``interrupt_min``, the
  setting current at that moment; ``>=`` counts), or a transcript with a word
  that is not a backchannel ("yeah", "ok", ...) arrives during the overlap
  or, after it, while the turn that speech belongs to has not yet been
  replied to (STT finals usually trail VAD) (``at`` = that transcript's
  ``t``).  The interrupted turn is the one whose reply is playing (``None``
  for audio with no turn, e.g. a greeting).
* ``config`` keys must be among the four settings, with finite numbers >= 0;
  otherwise the whole config is rejected.  No ordering between the settings
  is required.  Settings apply from that event onward.
* Times in results, ``end`` included, are rounded to 6 decimals.
* Percentiles in ``report`` are nearest-rank.
"""

import json
import math

__all__ = ["replay", "report"]

_SETTINGS = ("min_silence", "slow_silence", "max_wait", "interrupt_min")
_TYPES = ("vad", "stt", "agent_audio", "tool", "config", "end")
_BACKCHANNEL = frozenset(
    "yeah yea yes yep yup ya ok okay k alright right sure uh huh uhhuh "
    "mhm mhmm mm mmm hmm hm um umm ah oh aha got it cool fine".split()
)


def _num(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(float(v))
    except (OverflowError, ValueError):
        return False


def _r(x):
    return None if x is None else round(x, 6)


def _is_real(text):
    words = "".join(c.lower() if c.isalnum() else " " for c in text).split()
    return any(w not in _BACKCHANNEL for w in words)


def _finished(text):
    s = text.rstrip()
    return bool(s) and s[-1] in ".?!"


def _valid_settings(s):
    return all(_num(s[k]) and s[k] >= 0 for k in _SETTINGS)


def _check(ev):
    """Return an error code for a parsed event, or None if it is well formed."""
    if not isinstance(ev, dict):
        return "bad_json"
    t = ev.get("t")
    if not _num(t) or t < 0:
        return "bad_t"
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in _TYPES:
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
        name, phase = ev.get("name"), ev.get("phase")
        if not isinstance(name, str) or not name or not isinstance(phase, str):
            return "bad_field"
        if phase not in ("start", "end"):
            return "bad_tool"
    elif typ == "config":
        for k in ev:
            if k not in ("t", "type") and k not in _SETTINGS:
                return "bad_config"
    return None


class _Replayer:
    def __init__(self, settings):
        self.s = dict(settings)
        self.turns = []          # internal turn records
        self.interrupts = []
        self.errors = []
        self.end = None
        self.last_t = None
        self.cur = None          # open turn (not yet replied)
        self.replied = None      # latest replied turn
        self.audio_turn = None   # turn whose reply is playing
        self.speaking = False
        self.playing = False
        self.overlap = None      # dict(start, turn, counted, open, speech)
        self.tools = {}          # name -> (start_t, turn)

    # -- time ---------------------------------------------------------------
    def _advance(self, t):
        while True:
            cands = []
            cur = self.cur
            if cur is not None and not self.speaking and cur["deadline"] is not None \
                    and cur["deadline"] <= t:
                cands.append((cur["deadline"], 0))
            ov = self.overlap
            if ov is not None and ov["open"] and not ov["counted"] \
                    and ov["start"] + self.s["interrupt_min"] <= t:
                cands.append((ov["start"] + self.s["interrupt_min"], 1))
            if not cands:
                return
            at, kind = min(cands)
            if kind == 0:
                cur["reply_at"] = at
                cur["deadline"] = None
                self.replied = cur
                self.cur = None
            else:
                self._interrupt(at)

    def _interrupt(self, at):
        ov = self.overlap
        ov["counted"] = True
        turn = ov["turn"]
        if turn is not None:
            turn["interrupted"] = True
        self.interrupts.append({"at": _r(at), "turn": turn["n"] if turn else None})

    def _set_deadline(self, t):
        cur = self.cur
        if cur["finals"]:
            silence = self.s["min_silence"] if _finished(cur["finals"][-1]) \
                else self.s["slow_silence"]
        else:
            silence = self.s["max_wait"]
        cur["deadline"] = max(cur["user_end"] + silence, t)

    # -- events -------------------------------------------------------------
    def feed(self, lineno, raw):
        if not isinstance(raw, str):
            self.errors.append((lineno, "bad_json"))
            return
        s = raw.lstrip("\ufeff").strip()
        if not s or s.startswith("#"):
            return
        try:
            ev = json.loads(s)
        except Exception:
            self.errors.append((lineno, "bad_json"))
            return
        code = _check(ev)
        if code is None and ev["type"] == "config":
            merged = dict(self.s)
            merged.update({k: v for k, v in ev.items() if k in _SETTINGS})
            if not _valid_settings(merged):
                code = "bad_config"
        if code is None and self.end is not None:
            code = "after_end"
        if code is None and self.last_t is not None and ev["t"] < self.last_t:
            code = "out_of_order"
        if code is None and ev["type"] == "tool":
            open_ = ev["name"] in self.tools
            if ev["phase"] == "end" and not open_:
                code = "stray_tool"
            elif ev["phase"] == "start" and open_:
                code = "bad_tool"
        if code is not None:
            self.errors.append((lineno, code))
            return
        t = ev["t"]
        self.last_t = t
        self._advance(t)
        getattr(self, "_on_" + ev["type"])(ev, t)
        self._advance(t)

    def _on_vad(self, ev, t):
        if ev["speaking"]:
            if self.speaking:
                return
            self.speaking = True
            if self.cur is None:
                self.cur = {"n": len(self.turns) + 1, "finals": [], "partial": None,
                            "user_end": None, "deadline": None, "reply_at": None,
                            "first_audio": None, "tools": [], "tool_time": 0.0,
                            "interrupted": False}
                self.turns.append(self.cur)
            else:
                self.cur["deadline"] = None
            if self.playing:
                self._start_overlap(t)
        else:
            if not self.speaking:
                return
            self.speaking = False
            self._close_overlap()
            if self.cur is not None:
                self.cur["user_end"] = t
                self._set_deadline(t)

    def _start_overlap(self, t):
        self.overlap = {"start": t, "turn": self.audio_turn or self.replied,
                        "counted": False, "open": True, "speech": self.cur}

    def _close_overlap(self):
        ov = self.overlap
        if ov is None:
            return
        ov["open"] = False
        if ov["counted"] or ov["speech"] is None or ov["speech"] is not self.cur:
            self.overlap = None

    def _on_stt(self, ev, t):
        cur = self.cur
        text = ev["text"].strip()
        if cur is None:
            # Late transcript of the latest (already replied) turn.
            if self.turns and not self.speaking:
                last = self.turns[-1]
                if ev["final"]:
                    last["finals"].append(text)
                elif not any(last["finals"]):
                    last["partial"] = text
            return
        if ev["final"]:
            cur["finals"].append(text)
        else:
            cur["partial"] = text
        if not self.speaking and cur["user_end"] is not None:
            self._set_deadline(t)
        ov = self.overlap
        if ov is not None and not ov["counted"] and _is_real(text) \
                and (ov["open"] or ov["speech"] is cur):
            self._interrupt(t)

    def _on_agent_audio(self, ev, t):
        if ev["playing"]:
            if self.playing:
                return
            self.playing = True
            if self.replied is not None:
                if self.replied["first_audio"] is None:
                    self.replied["first_audio"] = t
                self.audio_turn = self.replied
            if self.speaking:
                self._start_overlap(t)
        else:
            if not self.playing:
                return
            self.playing = False
            self._close_overlap()

    def _on_tool(self, ev, t):
        name = ev["name"]
        if ev["phase"] == "start":
            turn = self.turns[-1] if self.turns else None
            self.tools[name] = (t, turn)
            if turn is not None:
                turn["tools"].append(name)
        else:
            start, turn = self.tools.pop(name)
            if turn is not None:
                turn["tool_time"] += t - start

    def _on_config(self, ev, t):
        for k in _SETTINGS:
            if k in ev:
                self.s[k] = ev[k]
        cur = self.cur
        if cur is not None and not self.speaking and cur["user_end"] is not None \
                and cur["deadline"] is not None:
            self._set_deadline(t)

    def _on_end(self, ev, t):
        self.end = t
        for start, turn in self.tools.values():
            if turn is not None:
                turn["tool_time"] += t - start
        self.tools = {}

    # -- output -------------------------------------------------------------
    def result(self):
        turns = []
        for tr in self.turns:
            text = " ".join(x for x in tr["finals"] if x) or tr["partial"] or ""
            lat = None
            if tr["first_audio"] is not None and tr["user_end"] is not None:
                lat = tr["first_audio"] - tr["user_end"]
            turns.append({
                "n": tr["n"],
                "text": text,
                "reply_at": _r(tr["reply_at"]),
                "user_end": _r(tr["user_end"]),
                "first_audio": _r(tr["first_audio"]),
                "latency": _r(lat),
                "tools": list(tr["tools"]),
                "tool_time": _r(tr["tool_time"]),
                "interrupted": tr["interrupted"],
            })
        return {"turns": turns, "interrupts": self.interrupts,
                "errors": self.errors, "end": _r(self.end)}


def replay(lines, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3) -> dict:
    """Replay an event log (list of JSON Lines strings) and return the turns."""
    settings = {"min_silence": min_silence, "slow_silence": slow_silence,
                "max_wait": max_wait, "interrupt_min": interrupt_min}
    for k, v in settings.items():
        if not _num(v) or v < 0:
            raise ValueError("%s must be a finite number >= 0, got %r" % (k, v))
    rp = _Replayer(settings)
    if isinstance(lines, (str, bytes)):
        if isinstance(lines, bytes):
            lines = lines.decode("utf-8", "replace")
        lines = lines.splitlines()
    try:
        items = list(lines) if lines is not None else []
    except TypeError:
        items = []
    for i, raw in enumerate(items, 1):
        try:
            rp.feed(i, raw)
        except Exception:  # defensive: never crash on a log line
            rp.errors.append((i, "bad_json"))
    return rp.result()


def _pct(sorted_vals, p):
    k = max(1, math.ceil(p / 100.0 * len(sorted_vals)))
    return sorted_vals[k - 1]


def _f(v):
    return "-" if not _num(v) else "%.3f" % v


def report(result: dict) -> str:
    """Render a replay result as the fixed-layout text report."""
    if not isinstance(result, dict):
        result = {}
    turns = result.get("turns") or []
    interrupts = result.get("interrupts") or []
    errors = result.get("errors") or []
    out = ["TURN REPORT",
           "turns: %d  interrupts: %d  errors: %d" % (len(turns), len(interrupts), len(errors)),
           "%2s  %8s  %7s  %5s  %-3s  %s" % ("#", "reply_at", "latency", "tools", "int", "text")]
    lats = []
    for tr in turns:
        if not isinstance(tr, dict):
            continue
        lat = tr.get("latency")
        if _num(lat):
            lats.append(lat)
        text = str(tr.get("text") or "").replace("\r", " ").replace("\n", " ")
        out.append("%2s  %8s  %7s  %5s  %-3s  %s" % (
            tr.get("n", ""), _f(tr.get("reply_at")), _f(lat),
            _f(tr.get("tool_time") or 0.0),
            "yes" if tr.get("interrupted") else "no", text))
    lats.sort()
    if lats:
        out.append("latency p50: %.3f  p90: %.3f  max: %.3f"
                   % (_pct(lats, 50), _pct(lats, 90), lats[-1]))
    else:
        out.append("latency p50: -  p90: -  max: -")
    if errors:
        out.append("errors:")
        for e in errors:
            try:
                ln, code = e
            except Exception:
                continue
            out.append("  line %s: %s" % (ln, code))
    return "\n".join(out)
