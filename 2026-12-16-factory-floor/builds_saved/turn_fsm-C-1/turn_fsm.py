"""Turn-taking state machine for a voice agent (Spec T2)."""

import math
import numbers

# Tolerance for "due at or before t" (A2): due times are sums of floats, so a timer that is
# exactly due by the spec's arithmetic may land a few ulps after t. Such a timer fires and
# reports at == t.
EPS = 1e-9

BACKCHANNEL = frozenset(["yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"])


def words(text):
    """W1: whitespace pieces, lowercased, ',.?!' stripped from both ends, empties dropped."""
    out = []
    for piece in text.split():
        w = piece.lower().strip(",.?!")
        if w:
            out.append(w)
    return out


def content_words(text):
    """W2: words that are not backchannel words."""
    return [w for w in words(text) if w not in BACKCHANNEL]


class TurnManager:
    def __init__(self, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
        self.min_silence = min_silence
        self.slow_silence = slow_silence
        self.max_wait = max_wait
        self.interrupt_min = interrupt_min

        self._last_t = None
        # VAD: starts not speaking; treated as having gone off at time 0.
        self._vad = False
        self._vad_on_t = None
        self._vad_off_t = 0.0
        # User turn.
        self._buffer = []          # stripped, non-empty finals since last reply
        self._partial = None       # pending partial (raw text) since last final
        # Agent audio.
        self._playing = False
        self._play_start = None
        self._interrupted = False  # an interrupt fired during this playback

    # ---- public API -------------------------------------------------------

    def on_vad(self, t, speaking):
        self._check_t(t)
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
        self._check_t(t)
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise TypeError("text must be a str, got %r" % type(text).__name__)
        actions = self._begin(t)
        if self._playing and not self._interrupted:
            if len(content_words(text)) >= 2:
                actions.append(("interrupt", t))
                self._interrupted = True
                self._handle_transcript(text, final)
            # else: B3, ignored entirely
        else:
            self._handle_transcript(text, final)
        return self._finish(t, actions)

    def on_agent_audio(self, t, playing):
        self._check_t(t)
        actions = self._begin(t)
        playing = bool(playing)
        if playing != self._playing:
            self._playing = playing
            if playing:
                self._play_start = t
                self._interrupted = False
            else:
                self._play_start = None
        return self._finish(t, actions)

    def tick(self, t):
        self._check_t(t)
        actions = self._begin(t)
        return self._finish(t, actions)

    # ---- internals --------------------------------------------------------

    def _handle_transcript(self, text, final):
        if final:
            s = text.strip()
            if s:
                self._buffer.append(s)
            self._partial = None
        else:
            self._partial = text

    def _reply_due(self):
        if self._vad:
            return None
        if self._buffer:
            last = self._buffer[-1]
            silence = self.min_silence if last.endswith((".", "?", "!")) else self.slow_silence
            return self._vad_off_t + silence
        if self._partial is not None and words(self._partial):
            return self._vad_off_t + self.max_wait
        return None

    def _reply_text(self):
        if self._buffer:
            return " ".join(self._buffer)
        return self._partial.strip()

    def _interrupt_due(self):
        if self._playing and not self._interrupted and self._vad:
            return max(self._vad_on_t, self._play_start) + self.interrupt_min
        return None

    def _fire_due(self, t, actions, clamp):
        """Fire every timer due at or before t, in time order (interrupt first on ties)."""
        while True:
            idue = self._interrupt_due()
            rdue = self._reply_due()
            cands = []
            if idue is not None and idue <= t + EPS:
                cands.append((self._snap(idue, t), 0))
            if rdue is not None and rdue <= t + EPS:
                cands.append((self._snap(rdue, t), 1))
            if not cands:
                return
            due, kind = min(cands)
            at = max(due, t) if clamp else due
            if kind == 0:
                actions.append(("interrupt", at))
                self._interrupted = True
            else:
                text = self._reply_text()
                self._buffer = []
                self._partial = None
                if text:
                    actions.append(("reply", text, at))

    @staticmethod
    def _snap(due, t):
        """A due time within EPS of t is treated as exactly t (float noise)."""
        return t if abs(due - t) <= EPS else due

    def _check_t(self, t):
        """E1: validate t without changing any state."""
        if isinstance(t, bool) or not isinstance(t, numbers.Real):
            raise TypeError("t must be a number, got %r" % type(t).__name__)
        if math.isnan(t):
            raise ValueError("t must not be NaN")
        if self._last_t is not None and t < self._last_t:
            raise ValueError("time went backwards: %r < %r" % (t, self._last_t))

    def _begin(self, t):
        self._last_t = t
        actions = []
        self._fire_due(t, actions, clamp=False)
        return actions

    def _finish(self, t, actions):
        # R4: anything that became due at or before t because of this event fires at t.
        self._fire_due(t, actions, clamp=True)
        actions.sort(key=lambda a: (a[-1], 0 if a[0] == "interrupt" else 1))
        return actions
