"""Turn-taking state machine for a voice agent (spec T2).

Decides when the user's turn has ended (reply) and when the user barges in over
the agent (interrupt). Driven by timestamped events; every method returns a list
of actions: ("reply", text, at) or ("interrupt", at).
"""

BACKCHANNEL = frozenset({"yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"})
_STRIP_CHARS = ",.?!"
# Tolerance for float sums like 0.2 + 0.1 when comparing due times (A2 inclusive).
_EPS = 1e-9


def _due(start, interval):
    """start + interval, rounded so exact-decimal inputs give exact-decimal results."""
    return round(start + interval, 12)


def _words(text):
    """W1: whitespace pieces, lowercased, ', . ? !' stripped from both ends, empties dropped."""
    out = []
    for piece in text.split():
        w = piece.lower().strip(_STRIP_CHARS)
        if w:
            out.append(w)
    return out


def _content_count(text):
    """W2: number of words that are not backchannel words (with multiplicity)."""
    return sum(1 for w in _words(text) if w not in BACKCHANNEL)


def _sort_key(action):
    return (action[-1], 0 if action[0] == "interrupt" else 1)


class TurnManager:
    def __init__(self, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
        self.min_silence = min_silence
        self.slow_silence = slow_silence
        self.max_wait = max_wait
        self.interrupt_min = interrupt_min

        self._last_t = None
        self._vad = False
        self._vad_on_t = None
        # Time VAD last went off. None until the first real VAD-off event: with no
        # known off time there is no reply timer yet (see BUILD_NOTES.md).
        self._vad_off_t = None

        self._playing = False
        self._play_start = None
        self._interrupted = False

        self._buffer = []      # stripped, non-empty finals since last reply
        self._partial = None   # pending partial (raw text)

    # ------------------------------------------------------------ derived timers

    def _reply_due(self):
        """Return (due, text) for the reply timer, or None."""
        if self._vad or self._vad_off_t is None:
            return None
        if self._buffer:
            last = self._buffer[-1]
            silence = self.min_silence if last.endswith((".", "?", "!")) else self.slow_silence
            return _due(self._vad_off_t, silence), " ".join(self._buffer)
        if self._partial is not None and _words(self._partial):
            return _due(self._vad_off_t, self.max_wait), self._partial.strip()
        return None

    def _interrupt_due(self):
        if self._playing and not self._interrupted and self._vad:
            return _due(max(self._vad_on_t, self._play_start), self.interrupt_min)
        return None

    # ------------------------------------------------------------ firing

    def _fire_reply(self, actions, text, at):
        if text:
            actions.append(("reply", text, at))
        self._buffer = []
        self._partial = None

    def _fire_interrupt(self, actions, at):
        actions.append(("interrupt", at))
        self._interrupted = True

    def _fire_due(self, t, actions, at_override=None):
        """Fire every timer due at or before t, in time order (interrupt first on ties).

        With at_override set, fired actions report that time instead of their due time.
        """
        while True:
            rd = self._reply_due()
            idue = self._interrupt_due()
            cands = []
            if idue is not None and idue <= t + _EPS:
                cands.append((min(idue, t), 0))
            if rd is not None and rd[0] <= t + _EPS:
                cands.append((min(rd[0], t), 1))
            if not cands:
                return
            due, kind = min(cands)
            at = due if at_override is None else at_override
            if kind == 0:
                self._fire_interrupt(actions, at)
            else:
                self._fire_reply(actions, rd[1], at)

    def _begin(self, t):
        if t != t:  # NaN would disable all later ordering checks (E1)
            raise ValueError("time is NaN")
        if self._last_t is not None and t < self._last_t:
            raise ValueError("time went backwards: %r < %r" % (t, self._last_t))
        self._last_t = t
        actions = []
        self._fire_due(t, actions)
        return actions

    def _finish(self, t, actions):
        # Anything the event itself made due at or before t fires now, at t (R4).
        self._fire_due(t, actions, at_override=t)
        actions.sort(key=_sort_key)
        return actions

    # ------------------------------------------------------------ public API

    def on_vad(self, t, speaking):
        actions = self._begin(t)
        speaking = bool(speaking)
        if speaking != self._vad:
            self._vad = speaking
            if speaking:
                self._vad_on_t = t
            else:
                self._vad_off_t = t
        return self._finish(t, actions)

    def on_transcript(self, t, text, final):
        # Validate before _begin so a bad call fires no timers and changes nothing.
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise TypeError("text must be a str, got %r" % type(text).__name__)
        actions = self._begin(t)
        if self._playing and not self._interrupted:
            if _content_count(text) >= 2:
                self._fire_interrupt(actions, t)
            else:
                return self._finish(t, actions)  # B3: ignored
        if final:
            s = text.strip()
            if s:
                self._buffer.append(s)
            self._partial = None
        else:
            self._partial = text
        return self._finish(t, actions)

    def on_agent_audio(self, t, playing):
        actions = self._begin(t)
        playing = bool(playing)
        if playing != self._playing:
            self._playing = playing
            if playing:
                self._play_start = t
                self._interrupted = False
        return self._finish(t, actions)

    def tick(self, t):
        actions = self._begin(t)
        actions.sort(key=_sort_key)
        return actions
