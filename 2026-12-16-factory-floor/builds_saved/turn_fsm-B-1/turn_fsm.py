"""Turn-taking state machine for a voice agent (Spec T2).

Decides when the user's turn has ended (reply) and when the user barges in
over the agent (interrupt). Driven by timestamped events; returns actions.
"""

BACKCHANNEL = frozenset({"yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"})
STRIP_CHARS = ",.?!"
END_PUNCT = (".", "?", "!")
EPS = 1e-9  # tolerance for float due-time arithmetic (e.g. 1.1 + 0.3)


def _due(base, interval):
    """base + interval, snapped to 9 decimals when the float sum only carries noise."""
    s = base + interval
    r = round(s, 9)
    return r if abs(s - r) <= 1e-12 * max(1.0, abs(s)) else s


def words(text):
    """W1: whitespace pieces, lowercased, ``,.?!`` stripped from both ends, empties dropped."""
    out = []
    for piece in text.split():
        w = piece.lower().strip(STRIP_CHARS)
        if w:
            out.append(w)
    return out


def content_count(text):
    """W2: number of non-backchannel words (duplicates counted)."""
    return sum(1 for w in words(text) if w not in BACKCHANNEL)


class TurnManager:
    def __init__(self, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
        self.min_silence = min_silence
        self.slow_silence = slow_silence
        self.max_wait = max_wait
        self.interrupt_min = interrupt_min

        self._last_t = None
        self._vad = False
        self._vad_on_t = None
        # Before any VAD event, VAD counts as off since the first accepted call.
        self._vad_off_t = None
        self._playing = False
        self._play_start = None
        self._interrupted = False
        self._buffer = []
        self._partial = None

    # ------------------------------------------------------------ timers

    def _reply_due(self):
        if self._vad:
            return None
        if self._buffer:
            last = self._buffer[-1]
            silence = self.min_silence if last.endswith(END_PUNCT) else self.slow_silence
            return (_due(self._vad_off_t, silence), " ".join(self._buffer))
        if self._partial is not None and words(self._partial):
            return (_due(self._vad_off_t, self.max_wait), self._partial)
        return None

    def _interrupt_due(self):
        if self._playing and not self._interrupted and self._vad:
            return _due(max(self._vad_on_t, self._play_start), self.interrupt_min)
        return None

    def _fire_due(self, t, clamp):
        out = []
        while True:
            reply = self._reply_due()
            intr = self._interrupt_due()
            cands = []
            if intr is not None and intr <= t + EPS:
                cands.append((intr, 0))
            if reply is not None and reply[0] <= t + EPS:
                cands.append((reply[0], 1))
            if not cands:
                return out
            due, kind = min(cands)
            at = t if (clamp or due > t) else due
            if kind == 0:
                self._interrupted = True
                out.append(("interrupt", at))
            else:
                out.append(("reply", reply[1], at))
                self._buffer = []
                self._partial = None

    # ------------------------------------------------------------ plumbing

    def _check_time(self, t):
        if t != t:
            raise ValueError("time is NaN")
        if self._last_t is not None and t < self._last_t:
            raise ValueError("time went backwards: %r < %r" % (t, self._last_t))
        if self._last_t is None and self._vad_off_t is None:
            self._vad_off_t = t
        self._last_t = t

    @staticmethod
    def _sorted(actions):
        return sorted(actions, key=lambda a: (a[-1], 0 if a[0] == "interrupt" else 1))

    def _run(self, t, handler):
        # Any exception leaves the manager exactly as it was before the call.
        saved = dict(self.__dict__)
        saved["_buffer"] = list(self._buffer)
        try:
            self._check_time(t)
            out = self._fire_due(t, clamp=False)
            if handler is not None:
                out.extend(handler())
            out.extend(self._fire_due(t, clamp=True))
        except Exception:
            self.__dict__.clear()
            self.__dict__.update(saved)
            raise
        return self._sorted(out)

    # ------------------------------------------------------------ public API

    def tick(self, t):
        return self._run(t, None)

    def on_vad(self, t, speaking):
        speaking = bool(speaking)

        def handle():
            if speaking == self._vad:
                return []
            self._vad = speaking
            if speaking:
                self._vad_on_t = t
            else:
                self._vad_off_t = t
            return []

        return self._run(t, handle)

    def on_agent_audio(self, t, playing):
        playing = bool(playing)

        def handle():
            if playing == self._playing:
                return []
            self._playing = playing
            if playing:
                self._play_start = t
                self._interrupted = False
            return []

        return self._run(t, handle)

    def on_transcript(self, t, text, final):
        def handle():
            out = []
            if self._playing and not self._interrupted:
                if content_count(text) >= 2:
                    self._interrupted = True
                    out.append(("interrupt", t))
                else:
                    return out  # B3: ignored
            if final:
                s = text.strip()
                if s:
                    self._buffer.append(s)
                self._partial = None
            else:
                self._partial = text.strip()
            return out

        return self._run(t, handle)
