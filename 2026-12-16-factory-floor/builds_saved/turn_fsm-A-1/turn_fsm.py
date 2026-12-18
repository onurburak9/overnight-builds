"""Turn-taking state machine for a voice agent (spec T2: turn_fsm)."""

BACKCHANNEL = frozenset(["yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"])
_STRIP = ",.?!"


def words(text):
    """W1: whitespace pieces, lowercased, `, . ? !` stripped from both ends, empties dropped."""
    out = []
    for piece in text.split():
        w = piece.lower().strip(_STRIP)
        if w:
            out.append(w)
    return out


def content_words(text):
    """W2: words that are not backchannel words."""
    return [w for w in words(text) if w not in BACKCHANNEL]


def _action_key(action):
    # Sort by time; on ties "interrupt" comes before "reply".
    return (action[-1], 0 if action[0] == "interrupt" else 1)


class TurnManager:
    def __init__(self, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
        self.min_silence = min_silence
        self.slow_silence = slow_silence
        self.max_wait = max_wait
        self.interrupt_min = interrupt_min

        self._last_t = None
        # VAD: starts off. Before any VAD event, "VAD last went off" is taken as t = 0.0.
        self._vad = False
        self._vad_on_t = None
        self._vad_off_t = 0.0
        # Agent audio.
        self._playing = False
        self._play_start = None
        self._interrupted = False  # an interrupt already fired during this playback
        # User turn.
        self._finals = []  # stripped, non-empty final texts since the last reply
        self._partial = None  # pending partial (raw text) since the last final
        # Timers (absolute due times) or None.
        self._reply_due = None
        self._int_due = None

    # ------------------------------------------------------------------ public API

    def on_vad(self, t, speaking):
        actions = self._begin(t)
        speaking = bool(speaking)
        if speaking != self._vad:
            self._vad = speaking
            if speaking:
                self._vad_on_t = t
            else:
                self._vad_off_t = t
        self._end(t, actions)
        return self._finish(actions)

    def on_transcript(self, t, text, final):
        actions = self._begin(t)
        if text is None:
            text = ""
        if self._playing and not self._interrupted:
            if len(content_words(text)) >= 2:
                self._fire_interrupt(t, actions)  # B2
                self._handle_transcript(text, final)
            # else B3: ignored entirely
        else:
            self._handle_transcript(text, final)
        self._end(t, actions)
        return self._finish(actions)

    def on_agent_audio(self, t, playing):
        actions = self._begin(t)
        playing = bool(playing)
        if playing != self._playing:
            self._playing = playing
            if playing:
                self._play_start = t
                self._interrupted = False  # B4: new playback can be interrupted again
            else:
                self._play_start = None
        self._end(t, actions)
        return self._finish(actions)

    def tick(self, t):
        actions = self._begin(t)
        return self._finish(actions)

    # ------------------------------------------------------------------ internals

    def _begin(self, t):
        """E1 check, then fire every timer due at or before t (A2)."""
        if self._last_t is not None and t < self._last_t:
            raise ValueError("time went backwards: %r < %r" % (t, self._last_t))
        self._last_t = t
        actions = []
        while True:
            due = []
            if self._int_due is not None and self._int_due <= t:
                due.append(("interrupt", self._int_due))
            if self._reply_due is not None and self._reply_due <= t:
                due.append(("reply", self._reply_due))
            if not due:
                break
            due.sort(key=lambda d: (d[1], 0 if d[0] == "interrupt" else 1))
            kind, at = due[0]
            if kind == "interrupt":
                self._fire_interrupt(at, actions)
            else:
                self._fire_reply(at, actions)
            self._recompute()
        return actions

    def _end(self, t, actions):
        """After handling an event: recompute timers; anything already due fires at t (R4)."""
        self._recompute()
        if self._int_due is not None and self._int_due <= t:
            self._fire_interrupt(t, actions)
            self._recompute()
        if self._reply_due is not None and self._reply_due <= t:
            self._fire_reply(t, actions)
            self._recompute()

    @staticmethod
    def _finish(actions):
        actions.sort(key=_action_key)  # stable sort
        return actions

    def _handle_transcript(self, text, final):
        if final:
            s = text.strip()
            if s:
                self._finals.append(s)
            self._partial = None
        else:
            self._partial = text

    def _fire_interrupt(self, at, actions):
        if self._interrupted:
            return
        actions.append(("interrupt", at))
        self._interrupted = True
        self._int_due = None

    def _fire_reply(self, at, actions):
        text = self._reply_text()
        self._finals = []
        self._partial = None
        self._reply_due = None
        if text:  # R6: never fire with empty text
            actions.append(("reply", text, at))

    def _reply_text(self):
        if self._finals:
            return " ".join(self._finals)
        if self._partial is not None and words(self._partial):
            return self._partial.strip()
        return ""

    def _recompute(self):
        # Reply timer (R2, R3, R5).
        self._reply_due = None
        if not self._vad:
            if self._finals:
                last = self._finals[-1]
                silence = self.min_silence if last.endswith((".", "?", "!")) else self.slow_silence
                self._reply_due = self._vad_off_t + silence
            elif self._partial is not None and words(self._partial):
                self._reply_due = self._vad_off_t + self.max_wait
        # Interrupt timer (B1, B5).
        self._int_due = None
        if self._playing and self._vad and not self._interrupted:
            start = max(self._vad_on_t, self._play_start)
            self._int_due = start + self.interrupt_min
