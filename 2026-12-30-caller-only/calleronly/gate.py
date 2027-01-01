"""LoudVAD: LiveKit's own voice detector, deaf to voices no louder than the room.

    vad = LoudVAD(inference.VAD())                       # log-only: counts what it would hold back (leave turn_handling out too, and nothing changes)
    session = AgentSession(vad=vad, turn_handling={"interruption": {"false_interruption_timeout": 1.0}}, ...); vad.follow(session)
    vad = LoudVAD(inference.VAD(), live=True)            # holds it back
    class MyAgent(Agent):                                # needed too: LiveKit stops the agent for any finished transcript, whatever the detector says
        def stt_node(self, audio, settings): return vad.words(Agent.default.stt_node(self, vad.hush(audio), settings))

    await vad.say(session, 'Hi, how can I help?')        # for the greeting and anything else said outright, instead of session.say

While the agent speaks, what the line carries most of the time is the room; the caller is the exception. So the room's level is learned from the agent's own
sentences (and from the moment before each, when the caller has just finished), and while the agent speaks a sound counts as the caller only when it is
`up` dB over it. In the caller's turn the door stays open longer after each loud sound, and it opens altogether when a voice has been held back for
`open_after` seconds, so nobody is shut out for good. Speech-to-text gets the untouched line in the caller's turn, and while the agent speaks nothing until someone stops it.
It extends LiveKit's VAD and VADStream the way its plugins do (a few underscore names). A quiet frame reaches the inner detector as silence, so its timing (how long a voice must last, when it ends) stays LiveKit's.
Known hole: a caller who talks over the very first sentence can be taken for the room, for about 5 s of the agent's speech.
A recogniser that doesn't stream needs its own detector: StreamAdapter(stt=..., vad=inference.VAD()), or LiveKit feeds this one twice.
One LoudVAD per call: it remembers one room."""
from __future__ import annotations
import asyncio, dataclasses, heapq, logging, re
from collections import deque
import numpy as np
from livekit import rtc
from livekit.agents import llm, stt, vad as _vad
STEP = .032                      # seconds in one step
def loudness(pcm): return float(10 * np.log10(np.mean(np.square(pcm.astype(np.float32))) + 1))
class Bar:
    """The level a sound has to reach. One `step` for each 32 ms: its loudness, what the agent is doing ('speaking', 'thinking', 'listening', 'waiting': it has something to say but LiveKit holds it until the line is quiet,
    or 'paused': stopped by a sound, not yet sure by whom), and whether
    the voice detector hears a voice in the untouched audio. Says whether the sound may count.
    up: dB over the room. q: the room is this percentile of what was heard. floor: never let in anything this far under the loudest voice of the caller's own
    turns. hold: steps a loud sound keeps the door open (hold_turn: the same in the caller's turn, so quiet word ends
    aren't cut). need: steps to learn from before the room counts as known, mem: how many it remembers. open_after: seconds of voice held back in the caller's turn before the door opens."""
    def __init__(self, up=9.0, q=80, floor=18.0, hold=12, hold_turn=22, top=30, need=20, open_after=4.0, mem=300):
        self.up, self.q, self.floor, self.hold, self.hold_turn, self.top, self.need = up, q, floor, hold, hold_turn, top, need
        self.open_after = open_after / STEP if open_after else 1e9; self.last = deque(maxlen=max(hold, hold_turn)); self.room = deque(maxlen=mem); self.wait = deque(maxlen=mem)
        self.best = deque(maxlen=900); self.high = None; self.ref = None; self.t = self.shut = 0; self.open = False
    def level(self, state='speaking'):
        """dB, or None while nothing is known (then everything counts, as without this)."""
        if self.open and state == 'listening': return None
        a = [] if self.ref is None else [self.ref + self.up]
        if self.high is not None: a.append(self.high - self.floor)
        return max(a) if a else None
    def passes(self, last, state):
        b = self.level(state); return b is None or max(list(last)[-(self.hold_turn if state == 'listening' else self.hold):]) >= b
    def step(self, db, state, voiced):
        self.last.append(db); self.t += 1; ok = self.passes(self.last, state); n = len(self.room)
        if state != 'listening': self.open = False; self.shut = 0
        if state == 'speaking' or state == 'thinking' and not (n >= self.need and voiced and ok) or state == 'paused' and n < self.need:
            self.room.append(db)
            if n + 1 >= self.need and self.t % 5 == 0 or n + 1 == self.need: self.ref = float(np.percentile(self.room, self.q))
        elif state == 'waiting':                # it may be the caller, so this counts only until the agent has spoken
            self.wait.append(db)
            if n < self.need <= len(self.wait) and self.t % 5 == 0: self.ref = float(np.percentile(self.wait, self.q))
        elif voiced and state == 'listening':
            self.best.append(db)
            if len(self.best) == self.top or len(self.best) > self.top and self.t % 5 == 0: self.high = heapq.nlargest(self.top, self.best)[-1]      # of their last half minute of voice, so one shout is forgotten
            if ok: self.shut = 0 if not self.open else self.shut
            else:
                self.shut += 1
                if self.shut >= self.open_after: self.open = True
        return ok
class LoudVAD(_vad.VAD):
    def __init__(self, inner: _vad.VAD, *, live=False, **bar):
        super().__init__(capabilities=inner.capabilities); self.inner, self.live = inner, live; self.state = 'listening'; self.voiced = False; self._free = None; self._session = self._said = None
        self.hits = deque(maxlen=3000); self.t = self.began = 0; self.dropped = []; self.talk = deque(maxlen=300); self._late = self._quiet = None      # each step's loudness, 0 without a voice; the step at which the agent's present sentence was asked for; lines `words` took for the room's; talk: was there a voice, in the steps in which the agent spoke
        self.bar = Bar(**bar); self.held = self.heard = 0.0      # seconds of voice held back (log-only: that would have been) while the agent spoke or waited to, seconds in all
    @property
    def model(self): return self.inner.model
    @property
    def provider(self): return self.inner.provider
    def follow(self, session):
        """Learn from the session what the agent is doing."""
        if session.turn_detection in ('stt', 'realtime_llm') or isinstance(session.llm, llm.RealtimeModel): logging.getLogger('calleronly').warning("LoudVAD doesn't help here: the turns are decided by the recogniser or the realtime model, which hear the untouched line")
        self._session = session; return self
    def _now(self):
        a = self._session; was = self.state
        if a is None: return self.state
        h = a.current_speech; self.state = a.agent_state
        if self.state == 'speaking': self._said = h
        elif h is not None and not h.done() and not h.interrupted and self.state == 'listening': self.state = 'paused' if h is self._said else 'waiting'
        if was == 'listening' != self.state: self.began = self.t
        return self.state
    def chatty(self, share=.35):
        """Does the room talk (a TV) or only make noise? In a room that doesn't, a voice under the bar is a caller who is hard to hear."""
        return len(self.talk) >= self.bar.need and sum(self.talk) >= share * len(self.talk)
    def _again(self, text, share=.6):
        """Was most of this said in one of the last lines thrown away? A caller nobody answers repeats themselves, a TV doesn't."""
        w = set(re.findall(r"[\w']+", text.lower())); return len(w) > 1 and any(len(w & set(re.findall(r"[\w']+", o.lower()))) >= max(2, share * len(w)) for o in self.dropped[-6:])
    def _loud(self, since, until=None):
        """Steps with a voice over the bar, as it is known now, between two moments."""
        b = self.bar.level(); a = max(0, len(self.hits) - (self.t - since)); return b is not None and sum(x >= b for x in list(self.hits)[a:None if until is None else max(a, len(self.hits) - (self.t - until))])
    @staticmethod
    def _join(old, ev):
        """The line `ev` with an earlier one in front."""
        if old is None: return ev
        a = ev.alternatives[0]; return dataclasses.replace(ev, alternatives=[dataclasses.replace(a, text=f'{old.alternatives[0].text} {a.text}')] + ev.alternatives[1:])
    async def words(self, events, need=6, own=True):
        """For stt_node, round what the recogniser sends back. LiveKit stops the agent for good at any finished line, and a TV gives it plenty: words from before the agent spoke are finished only once `hush` turns the line silent.
        So while the agent speaks, or has something to say, a line counts only if a voice was over the bar for `need` steps since then (before the agent is heard: at any time in that line, as their last words often come in late, and LiveKit then answers the whole turn). If the caller was in it earlier it is kept for when the agent has finished, or for their next line; the rest goes to `dropped`.
        Their last words count at once in the first 2.5 s of a reply, as LiveKit has it: the agent stops and answers the whole of what they said, not half of it now and half later.
        own=True: in the caller's turn too, a line in which no voice was over the bar is the room talking to itself, and no turn, if this room talks at all (`chatty`). It is handed over after all if the door opens (`open_after`) or if it is said again. Far fewer replies to the TV; now and then a caller has to say something twice. own=False: every line in the caller's turn counts. Log-only: everything passes."""
        seen = 0; grace = -1; T = stt.SpeechEventType; it = aiter(events); nxt = None
        try:
            while True:
                nxt = nxt or asyncio.ensure_future(anext(it, None))
                if self._quiet and self._now() != 'listening': self._quiet = None
                if self._quiet and self.bar.open: self._late, self._quiet = self._join(self._late, self._quiet), None; self.dropped.pop()      # the door opened: it was a quiet caller all along
                if self._late or self._quiet:           # their unanswered words, once the agent has had its say
                    await asyncio.wait([nxt], timeout=.1)
                    if not nxt.done():
                        if self.live and self._late and self._now() == 'listening': ev, self._late = self._late, None; yield ev
                        continue
                ev = await nxt; nxt = None
                if ev is None: break
                if not isinstance(ev, stt.SpeechEvent) or not ev.alternatives or not ev.alternatives[0].text: yield ev; continue
                end = ev.type == T.FINAL_TRANSCRIPT; now = self._now(); a = ev.alternatives[0]
                ok = now == 'listening' and (not own or self.bar.open or not self.chatty()) or self.bar.level() is None or self.t <= grace or now in ('speaking', 'paused') and self.t - self.began < 2.5 / STEP and self._loud(seen, self.began) >= need or self._loud(seen if now in ('thinking', 'waiting', 'listening') else max(seen, self.began)) >= (3 if now == 'listening' else need)
                if ok and now == 'paused' and self.live and self._said is not None and self.bar.level() is not None and self._said.allow_interruptions and not self._said.interrupted: self._said.interrupt()      # somebody stopped the agent and said words: without this it would go on with the old sentence after `false_interruption_timeout`, often just before the recogniser has finished theirs
                if end and not ok and now == 'listening' and self._again(a.text): ok = self.bar.open = True      # and their voice counts for the rest of this turn
                if end:
                    if (ok or self._loud(seen, self.began) >= need) and self._late and self.live: ev = self._join(self._late, ev); self._late = None
                    if ok: self._quiet = None
                    elif now == 'listening': n = self._quiet; self._quiet = self._join(n, ev); self.dropped[-1:] = [self._quiet.alternatives[0].text] if n else self.dropped[-1:] + [a.text]
                    else:
                        if self._loud(seen, self.began) >= need: self._late = ev
                        else: self.dropped.append(a.text)
                    grace = self.t + 10 if ok and now != 'listening' else -1          # a recogniser that is handed a second of sound at once may send two lines at once
                    seen = self.t
                if ok or not self.live: yield ev
        finally:
            if nxt is not None: nxt.cancel()
    async def say(self, session, text, *, most=3.0, **kw):
        """session.say for a room with a TV in it. LiveKit keeps the agent waiting for a quiet line, which with a TV on never comes, so this starts at once and can't be stopped until
        the room is known and shut out (about 0.7 s). From then on the caller can stop it as usual. Returns the speech handle."""
        if not self.live: return session.say(text, **kw)
        if len(self.bar.room) < self.bar.need: session.clear_user_turn()       # what the room said before the greeting would be taken for the caller's turn half a second from now, and stop it
        h = session.say(text, **kw); t = asyncio.get_running_loop().time()
        if not h.allow_interruptions: return h                                  # it was never to be stopped
        h.allow_interruptions = False
        async def free():
            while not h.done() and not (len(self.bar.room) >= self.bar.need and session.user_state != 'speaking') and asyncio.get_running_loop().time() < t + most: await asyncio.sleep(.02)
            if not h.done(): h.allow_interruptions = True
        self._free = asyncio.create_task(free()); return h
    greet = say
    async def hush(self, audio, keep=1.2, much=4, turn=False, before=.32, after=1.0):
        """For stt_node. While the agent speaks the recogniser gets silence, and the last `keep` seconds are kept back: if a voice then stops the agent they are handed over at once,
        so none of the caller's first words are lost. They are handed over too if `much` steps of them were over the bar (a caller too brief to stop the agent). The caller's own turn goes through with no delay. turn=False, the default: untouched. turn=True: sound under the bar is silent there too, and the last `before` seconds are handed over when the caller speaks up.
        turn='end': untouched until the caller has been over the bar and then under it for `after` seconds; from there silence, so that a TV can't keep their line from being finished. Log-only: everything passes."""
        wait = deque(); q = np.zeros(0, np.int16); last = deque(maxlen=max(self.bar.hold, self.bar.hold_turn)); own = False; pre = deque(maxlen=int(before / STEP)); most = int(keep / STEP); let = False; tail = int(after / STEP); up = 0; low = 0      # up: steps over the bar in this turn, low: steps since the last
        async for f in audio:
            if not self.live: yield f; continue
            n = int(f.sample_rate * STEP); q = np.concatenate([q, np.frombuffer(f.data, np.int16)[::f.num_channels]])
            while len(q) >= n:
                w, q = q[:n], q[n:]; now = self._now()
                if now != 'speaking':
                    if not own: last.clear(); let = False; up = low = 0
                    while wait: x, ok, _ = wait.popleft(); yield self._out(x, ok or now == 'paused', f.sample_rate)
                    own = True; last.append(loudness(w)); b = self.bar.level('listening'); over = b is not None and last[-1] >= b; up += over; low = 0 if over or b is None else low + 1
                    if turn and (up >= 3 and low > tail if turn == 'end' else not self.bar.passes(last, 'listening')):
                        pre.append(w); yield self._out(w, False, f.sample_rate); continue
                    while pre: yield self._out(pre.popleft(), True, f.sample_rate)      # a word's soft start, again and in full: silence can't wait, the recogniser ends its line by it
                    yield self._out(w, True, f.sample_rate)
                else:
                    if own:
                        last.clear(); pre.clear(); own = False
                        for _ in range(most): yield self._out(w, False, f.sample_rate)      # silence at once, not after `keep`: the recogniser can finish the caller's line
                    known = len(self.bar.room) >= self.bar.need; last.append(loudness(w)); wait.append((w, known and self.bar.passes(last, 'speaking'), known and last[-1] >= self.bar.level()))
                    if len(wait) > most: let = sum(o for *_, o in wait) >= much or let and wait[0][1]; yield self._out(wait.popleft()[0], let, f.sample_rate)
        for x, ok, _ in wait: yield self._out(x, ok, f.sample_rate)
    def _out(self, w, ok, rate): return rtc.AudioFrame((w if ok or not self.live else np.zeros_like(w)).tobytes(), rate, 1, len(w))
    def stream(self): return _Stream(self)      # a new stream (agent handoff) keeps what was learned
class _Stream(_vad.VADStream):
    """Two copies of the inner detector: one on the untouched audio (is there a voice at all?), one on what the bar lets through (that one LiveKit hears)."""
    def __init__(self, v): self.v = v; self.s = v.inner.stream(); self.raw = v.inner.stream() if v.live else self.s; super().__init__(v)
    async def _main_task(self):
        v = self.v; q = np.zeros(0, np.int16)
        async def pull(s):
            async for ev in s:
                if s is self.raw and ev.type == _vad.VADEventType.INFERENCE_DONE: v.voiced = ev.probability >= .5
                if s is self.s: self._event_ch.send_nowait(ev)
        t = [asyncio.create_task(pull(s)) for s in {self.s, self.raw}]
        try:
            async for f in self._input_ch:
                if isinstance(f, self._FlushSentinel): [s.flush() for s in {self.s, self.raw}]; q = q[:0]; continue
                n = int(f.sample_rate * STEP); q = np.concatenate([q, np.frombuffer(f.data, np.int16)[::f.num_channels]])
                while len(q) >= n:
                    w, q = q[:n], q[n:]; db = loudness(w); ok = v.bar.step(db, v._now(), v.voiced); v.hits.append(db if v.voiced else 0.); v.t += 1; v.state == 'speaking' and v.talk.append(v.voiced); v.heard += STEP; v.held += STEP if v.voiced and not ok and v.state != 'listening' else 0
                    self.s.push_frame(v._out(w, ok, f.sample_rate))
                    if self.raw is not self.s: self.raw.push_frame(rtc.AudioFrame(w.tobytes(), f.sample_rate, 1, n))
            [s.end_input() for s in {self.s, self.raw}]; await asyncio.gather(*t)
        finally:
            for x in t: x.cancel()
            for s in {self.s, self.raw}: await s.aclose()
