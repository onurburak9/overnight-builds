"""AMD stage machine with LiveKit AMD v2's documented semantics. INFERRED FROM LIVEKIT DOCS, NOT SOURCE
(docs.livekit.io/telephony/features/answering-machine-detection, Dec 2026), plus one addition of ours: a
`beep` audio event releases the voicemail message.

Feed it per-turn predictions (human, machine-vm, machine-screening, machine-ivr, wait, uncertain,
machine-unavailable) and audio events; it says what the agent may do.
"""
STAGE_SETTING = {"machine-vm", "machine-screening", "machine-ivr"}
COMPLETING = {"human", "machine-unavailable"}

class AMDStages:
    def __init__(self, max_uncertain=3, idle_timeout=10.0, timeout=60.0, silence=1.5, wait_for_beep=True,
                 grace=2.0, restart_on_beep=False, listen=10.0):
        self.stage = None; self.done = None; self.reason = None
        self.uncertain = 0; self.vm_played = False
        self.max_uncertain, self.idle_timeout, self.timeout, self.silence = max_uncertain, idle_timeout, timeout, silence
        self.wait_for_beep = wait_for_beep
        # ours (Dec 18): listen-and-restart. Leave the message after silence (+ grace) without a beep, keep listening,
        # and restart it once if a beep comes within `listen` s (the recording starts at the beep)
        self.grace, self.restart_on_beep, self.listen = grace, restart_on_beep, listen
        self.vm_at = None; self.restarted = False; self.beep_t = None
        self.beep_heard = False; self.last_speech = 0.0; self.speaking = False
        self.actions = []

    def _finish(self, cat, reason, t):
        if self.done is None:
            self.done, self.reason = cat, reason
            if cat == "machine-unavailable":
                self.actions.append(("cancel_speech", t))
            self.actions.append(("completed", t))

    def turn(self, category, t):
        """A classified participant turn that ended at time t."""
        if self.done:
            return
        self.last_speech = t
        if category in COMPLETING:
            return self._finish(category, "finished", t)
        if category in STAGE_SETTING:
            self.stage = category; self.uncertain = 0
        elif category == "uncertain":
            self.uncertain += 1
            if self.uncertain >= self.max_uncertain:
                return self._finish(self.stage or "uncertain", "max_uncertain_turns", t)
        elif category == "wait":
            self.uncertain = 0          # stage holds, agent stays silent

    def audio(self, event, t):
        if self.done:
            return
        if event == "speech_start":
            self.speaking = True
        elif event == "speech_end":
            self.speaking = False; self.last_speech = t
        elif event == "beep":
            self.beep_heard = True; self.last_speech = t; self.beep_t = t

    def tick(self, t):
        """Call regularly. Returns the action the agent may take now, or None."""
        if self.done:
            return None   # review (Dec 18): the restart check used to run first, so it could fire after a timeout
        if self.restart_on_beep and self.vm_played and not self.restarted and self.beep_t is not None \
                and self.beep_t > self.vm_at and self.beep_t - self.vm_at <= self.listen:
            self.restarted = True; self.actions.append(("restart_voicemail", t)); return "restart_voicemail"
        if t >= self.timeout:
            self._finish(self.stage or "uncertain", "timeout", t); return None
        if not self.speaking and t - self.last_speech >= self.idle_timeout:
            self._finish(self.stage or "uncertain", "idle_timeout", t); return None
        if self.speaking:
            return None                                   # replies are gated while the machine talks
        if self.stage == "machine-vm" and not self.vm_played:
            ready = self.beep_heard or not self.wait_for_beep
            if ready and t - self.last_speech >= (0.0 if self.beep_heard else self.silence):
                self.vm_played = True; self.vm_at = t; self.actions.append(("leave_voicemail", t)); return "leave_voicemail"
            if self.wait_for_beep and not self.beep_heard and t - self.last_speech >= self.silence + self.grace:
                self.vm_played = True; self.vm_at = t; self.actions.append(("leave_voicemail", t)); return "leave_voicemail"
            return None
        if self.stage in ("machine-ivr", "machine-screening") and t - self.last_speech >= self.silence:
            act = "answer_menu" if self.stage == "machine-ivr" else "answer_screening"
            if not self.actions or self.actions[-1][0] != act:
                self.actions.append((act, t)); return act
        return None
