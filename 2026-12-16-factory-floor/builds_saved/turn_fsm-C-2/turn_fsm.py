"""Turn-taking state machine for a voice agent (spec T2: turn_fsm).

Standard library only.
"""

import math

BACKCHANNEL = frozenset(["yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"])


def words(text):
    """W1: whitespace pieces, lowercased, ',.?!' stripped from both ends, empties dropped."""
    out = []
    for piece in text.split():
        w = piece.lower().strip(",.?!")
        if w:
            out.append(w)
    return out


def _q(x):
    """Round a computed due time so exact decimal inputs compare exactly
    (e.g. 0.6 + 0.3 is reported and compared as 0.9, not 0.8999999999999999)."""
    return round(x, 9)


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
        # VAD state (E2): starts not speaking. Before any VAD event the user is
        # treated as having gone quiet at the time of the first call (session
        # start), so the normal silence wait applies (R6).
        self._vad = False
        self._vad_on_t = None
        self._vad_off_t = None
        # Agent audio state (E2): starts not playing.
        self._playing = False
        self._play_start_t = None
        self._interrupted = False  # an interrupt already fired during this playback
        # User turn (R1).
        self._buffer = []          # non-empty stripped final texts since last reply
        self._partial = None       # pending partial (stripped) since last final

    # ------------------------------------------------------------------ timers
    def _reply_due(self):
        """Return (due_time, text) of the pending reply, or None."""
        if self._vad:
            return None
        if self._buffer:
            last = self._buffer[-1]
            silence = self.min_silence if last.endswith((".", "?", "!")) else self.slow_silence
            return _q(self._vad_off_t + silence), " ".join(self._buffer)
        if self._partial is not None and words(self._partial):
            return _q(self._vad_off_t + self.max_wait), self._partial
        return None

    def _interrupt_due(self):
        if self._playing and not self._interrupted and self._vad:
            return _q(max(self._vad_on_t, self._play_start_t) + self.interrupt_min)
        return None

    def _fire_reply(self, text, at, actions):
        if text:  # R6: never fire with empty text
            actions.append(("reply", text, at))
        self._buffer = []
        self._partial = None

    def _fire_interrupt(self, at, actions):
        actions.append(("interrupt", at))
        self._interrupted = True

    def _fire_due(self, t, actions, clamp):
        """Fire every timer due at or before t, in time order.

        With clamp=False an action's time is its due time (timers that came due
        between calls); with clamp=True a due time already in the past is
        reported at t (timers created by the current event, R4).
        """
        while True:
            cands = []
            i = self._interrupt_due()
            if i is not None and i <= t:
                cands.append((i, 0, None))
            r = self._reply_due()
            if r is not None and r[0] <= t:
                cands.append((r[0], 1, r[1]))
            if not cands:
                return
            cands.sort(key=lambda c: (c[0], c[1]))
            due, kind, text = cands[0]
            at = max(due, t) if clamp else due
            if kind == 0:
                self._fire_interrupt(at, actions)
            else:
                self._fire_reply(text, at, actions)

    def _begin(self, t):
        if isinstance(t, float) and math.isnan(t):
            raise ValueError("time is NaN")
        if self._last_t is not None and t < self._last_t:
            raise ValueError("time went backwards: %r < %r" % (t, self._last_t))
        if self._last_t is None:
            self._vad_off_t = t  # session start: VAD has been off since now
        self._last_t = t
        actions = []
        self._fire_due(t, actions, clamp=False)
        return actions

    def _end(self, t, actions):
        self._fire_due(t, actions, clamp=True)
        actions.sort(key=lambda a: (a[-1], 0 if a[0] == "interrupt" else 1))
        return actions

    # --------------------------------------------------------------- public API
    def tick(self, t):
        actions = self._begin(t)
        return self._end(t, actions)

    def on_vad(self, t, speaking):
        actions = self._begin(t)
        speaking = bool(speaking)
        if speaking != self._vad:
            self._vad = speaking
            if speaking:
                self._vad_on_t = t
            else:
                self._vad_off_t = t
        return self._end(t, actions)

    def on_agent_audio(self, t, playing):
        actions = self._begin(t)
        playing = bool(playing)
        if playing != self._playing:
            self._playing = playing
            if playing:
                self._play_start_t = t
                self._interrupted = False
        return self._end(t, actions)

    def on_transcript(self, t, text, final):
        actions = self._begin(t)
        if self._playing and not self._interrupted:
            if len(content_words(text)) >= 2:
                self._fire_interrupt(t, actions)  # B2
            else:
                return self._end(t, actions)      # B3: ignored
        stripped = text.strip()
        if final:
            if stripped:
                self._buffer.append(stripped)
            self._partial = None
        else:
            self._partial = stripped
        return self._end(t, actions)
