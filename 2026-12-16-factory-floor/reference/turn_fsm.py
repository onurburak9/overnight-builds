"""Reference implementation for spec T2 (turn_fsm). Hidden from builders."""

BACKCHANNEL = {"yeah", "uh-huh", "mm-hmm", "ok", "okay", "right", "sure"}


def words(text):
    out = []
    for w in text.split():
        w = w.lower().strip(",.?!")
        if w:
            out.append(w)
    return out


def content_words(text):
    return [w for w in words(text) if w not in BACKCHANNEL]


class TurnManager:
    def __init__(self, min_silence=0.5, slow_silence=1.2, max_wait=3.0, interrupt_min=0.3):
        self.min_silence = min_silence
        self.slow_silence = slow_silence
        self.max_wait = max_wait
        self.interrupt_min = interrupt_min
        self.last_t = None
        self.speaking = False
        self.vad_on_t = None
        self.vad_off_t = 0.0
        self.playing = False
        self.play_start = None
        self.interrupted = False
        self.finals = []
        self.partial = None

    # ---- timers -------------------------------------------------------
    def _reply_due(self):
        if self.speaking:
            return None
        if self.finals:
            last = self.finals[-1]
            silence = self.min_silence if last.endswith((".", "?", "!")) else self.slow_silence
            return self.vad_off_t + silence
        if self.partial and words(self.partial):
            return self.vad_off_t + self.max_wait
        return None

    def _interrupt_due(self):
        if self.playing and not self.interrupted and self.speaking:
            return max(self.vad_on_t, self.play_start) + self.interrupt_min
        return None

    def _fire_until(self, t):
        acts = []
        while True:
            ri, rr = self._interrupt_due(), self._reply_due()
            cands = [(x, k) for x, k in ((ri, 0), (rr, 1)) if x is not None and x <= t]
            if not cands:
                return acts
            at, kind = min(cands)
            if kind == 0:
                self.interrupted = True
                acts.append(("interrupt", at))
            else:
                acts.append(("reply", self._text(), at))
                self.finals, self.partial = [], None

    def _text(self):
        if self.finals:
            return " ".join(self.finals)
        return self.partial.strip()

    def _begin(self, t):
        if self.last_t is not None and t < self.last_t:
            raise ValueError("time went backwards")
        self.last_t = t
        return self._fire_until(t)

    @staticmethod
    def _sort(acts):
        return sorted(acts, key=lambda a: (a[-1], 0 if a[0] == "interrupt" else 1))

    # ---- events -------------------------------------------------------
    def tick(self, t):
        return self._sort(self._begin(t))

    def on_vad(self, t, speaking):
        acts = self._begin(t)
        if speaking != self.speaking:
            self.speaking = speaking
            if speaking:
                self.vad_on_t = t
            else:
                self.vad_off_t = t
        acts += self._fire_until(t)
        return self._sort(acts)

    def on_agent_audio(self, t, playing):
        acts = self._begin(t)
        if playing != self.playing:
            self.playing = playing
            if playing:
                self.play_start = t
                self.interrupted = False
        acts += self._fire_until(t)
        return self._sort(acts)

    def on_transcript(self, t, text, final):
        acts = self._begin(t)
        if self.playing and not self.interrupted:
            if len(content_words(text)) >= 2:
                self.interrupted = True
                acts.append(("interrupt", t))
            else:
                return self._sort(acts)
        if final:
            s = text.strip()
            if s:
                self.finals.append(s)
            self.partial = None
            due = self._reply_due()
            if self.finals and due is not None and due <= t:
                acts.append(("reply", self._text(), t))
                self.finals, self.partial = [], None
        else:
            self.partial = text
        acts += self._fire_until(t)
        return self._sort(acts)
