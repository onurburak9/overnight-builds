"""Let a recogniser that can't stream hear a whole phone number or address, not one piece per pause. For LiveKit Agents 1.8+, public API only.

    ears = WholeAnswer(stt=openai.STT(model="gpt-4o-transcribe"), vad=vad)      # in place of stt.StreamAdapter(stt=..., vad=...)
    session = AgentSession(stt=ears, ...); ears.follow(session)                # always: hears the agent's questions and when a turn is over

The question is read from the agent's last line. When your code knows it, say so:

    with ears.asking("phone number"):
        number = await GetPhoneNumberTask()

LiveKit's StreamAdapter sends each stretch of speech on its own and adds the texts up, so a word cut from its neighbours stays wrong. After one of
these questions this sends the whole answer so far again at each pause and hands the text over once:
    the number is whole          at once; LiveKit's ordinary wait follows
    it isn't, and no more comes  after `hold` seconds of silence; LiveKit then replies straight away unless its own wait is longer
    no digit yet ("yes, it's")   after `keep` seconds; "why do you need it?" waits that long too
    the caller goes on           nothing is handed over yet; the next pause sends it all again
Once some text has been handed over, the rest of that turn is on LiveKit's ordinary waits. LiveKit doesn't end a turn it has no text for, so this is also the longer wait: use it instead of Patience, not with it. While it waits the text so
far goes out as an interim transcript. Every other answer is treated as StreamAdapter does. Cost: a longer recording is sent at each pause (evals/live_whole.py counts it).

One WholeAnswer for each session. If you set AgentSession(transcription_timeout=...), keep it above `hold`; keep `hold` above the slowest answer of your recogniser. When one line asks for two things, only the first
is protected. commit_user_turn() may take the text so far; it isn't handed over again. When the newest words take longer than the hold to recognise, the text before
them goes out on time and they follow as an ordinary piece. A noise without words doesn't start the hold again, and
noises that keep interrupting a slow recogniser delay the text by at most twice the hold.
"""
import asyncio, collections, contextlib, dataclasses, logging, re, time, weakref
from livekit.agents import stt, utils, vad as V
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, NOT_GIVEN, APIConnectOptions
from .enough import DONE, state
from .questions import asked

log = logging.getLogger('patience')
FINAL, INTERIM = stt.SpeechEventType.FINAL_TRANSCRIPT, stt.SpeechEventType.INTERIM_TRANSCRIPT
LEAD = .5             # seconds kept from before the voice detector noticed speech
LONGEST = 60.0        # hand over what there is after this many seconds: recognisers and bills have limits
NOISE = .5            # a sound shorter than this may be a cough or a door
OVER = 3.5            # after this much silence a new stretch of speech is a new turn: longer than LiveKit's own longest wait (2.5)

def _plain(text): return ' '.join(re.findall(r"[\w']+", text.lower()))

class WholeAnswer(stt.StreamAdapter):
    def __init__(self, *, stt, vad, hold=3.0, keep=.8, done=None, classify=asked):
        super().__init__(stt=stt, vad=vad); self.capabilities.interim_results = True
        self.hold, self.keep = {k: hold for k in DONE} if isinstance(hold, (int, float)) else dict(hold), keep
        self.done, self.classify = dict(DONE if done is None else done), classify
        self.kind, self._asked, self._fixed, self._session, self._streams = None, None, False, None, weakref.WeakSet()
    def follow(self, session):
        old = self._session and self._session()
        if old is not None and old is not session: log.warning('one WholeAnswer for two sessions: only the newer one is followed. Give each its own.')
        self.unfollow(); session.on('conversation_item_added', self._item); session.on('user_input_transcribed', self._final); self._session = weakref.ref(session)
    def unfollow(self):
        s = self._session and self._session()
        if s: s.off('conversation_item_added', self._item); s.off('user_input_transcribed', self._final)
        self._session = None
    def _final(self, ev):
        """A final text we didn't send: commit_user_turn() has turned our interim into one."""
        if not ev.is_final: return
        for s in list(self._streams):
            if ev.transcript in s.sent: s.sent.remove(ev.transcript)
            else: s.taken(ev.transcript)
    def _hush(self):
        """The caller is answering over the agent, and LiveKit has paused it. Only a final text keeps it from talking on after `false_interruption_timeout` (2 s), sooner than we hand one over."""
        s = self._session and self._session(); now = s and s.current_speech
        if now and s.agent_state == 'listening' and now.allow_interruptions and not now.interrupted: s.interrupt()
    def _item(self, ev):
        m = ev.item
        if getattr(m, 'type', None) != 'message': return
        if m.role == 'user':
            for s in list(self._streams): s.taken(m.text_content or '')
            if self.kind and not self._fixed and self._whole(m.text_content or ''): self.kind = None      # answered; "say that again" brings it back
        if self._fixed or m.role != 'assistant' or not m.text_content: return
        k = self.classify(m.text_content)
        if k == 'again': self.kind = self._asked; return
        if k == 'more' or getattr(m, 'interrupted', False) and k is None: return      # still the same answer
        self.kind = self._asked = k if k in self.hold else None
    def _whole(self, text):
        try: return state(self.kind, text, self.done) == 'complete'
        except Exception: return False
    @contextlib.contextmanager
    def asking(self, what):
        if what not in self.hold: raise KeyError(f'no hold set for {what!r}; known: {sorted(self.hold)}')
        before = self.kind, self._fixed; self.kind = self._asked = what; self._fixed = True
        try: yield self
        finally: self.kind, self._fixed = before if before[1] else (None, False)
    async def aclose(self): self.unfollow(); await super().aclose()
    def stream(self, *, language=NOT_GIVEN, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        s = _Stream(self, language, conn_options); self._streams.add(s); return s

class _Stream(stt.RecognizeStream):
    """An answer is open from its first sound (`since`) until its text is handed over; until then all its sound is kept, so nothing can fall between two pauses."""
    def __init__(self, ears, language, conn_options):
        super().__init__(stt=ears, conn_options=APIConnectOptions(max_retry=0, timeout=conn_options.timeout))      # recognize() retries by itself
        self.ears, self.language, self.opts = ears, language, conn_options
        self.kept, self.heard = collections.deque(), 0.0      # (when it began, frame); seconds of sound so far
        self.past = 0.0            # where the last stretch of speech ended: a new answer never reaches back over it
        self.since = None          # where the open answer began
        self.kind = None           # what it answers
        self.last = None           # its newest text: (words, when the speech ended)
        self.reach = 0.0           # how far that text reaches: what was said after it still has to be recognised
        self.at, self.clock = 0.0, (0.0, 0.0)      # how far the voice detector has got: on a busy machine it runs behind `heard`
        self.sent = collections.deque(maxlen=8)      # final texts LiveKit hasn't reported back yet
        self.held = None           # the task that recognises it and waits
        self.given = False         # LiveKit already holds text of the turn that is going on, so it won't wait for more
        self.shown = []            # interim texts of the open answer and how far each reaches: LiveKit may take one of them
        self.speaking, self.ended = False, 0.0
        self.began, self.talked = 0.0, 0.0         # where this stretch of speech began; when the last one ended that was longer than a noise
        self.pieces = asyncio.Queue()
    async def _metrics_monitor_task(self, events):
        async for _ in events: pass
    def _keep(self, f):
        self.kept.append((self.heard, f)); self.heard += f.duration; edge = max(self.at - 5 if self.since is None else self.since, self.heard - 2 * LONGEST)
        while self.kept and self.kept[0][0] + self.kept[0][1].duration <= edge: self.kept.popleft()
    def _sound(self, first): return [f for t, f in self.kept if t + f.duration > first and t < self.at]
    def _place(self, e):
        """Seconds of sound the detector had read at this event. Its clock starts again after a flush; a detector without one is taken to keep up."""
        base, was = self.clock; base += was if e.timestamp < was else 0; self.clock = base, e.timestamp
        self.at = base + e.timestamp if 0 < e.timestamp and base + e.timestamp <= self.heard + .1 else self.heard
    async def _ask(self, frames, opts=None):
        r = await self.ears.wrapped_stt.recognize(buffer=utils.merge_frames(frames), language=self.language, conn_options=opts or self.opts)
        getattr(self, '_mark_provider_progress', lambda: None)()      # not in 1.8.0
        return r.alternatives[0] if r.alternatives and r.alternatives[0].text else None
    def _say(self, kind, words, ended):
        if kind == FINAL and self.ears._session is not None: self.sent.append(words.text)
        self._event_ch.send_nowait(stt.SpeechEvent(type=kind, alternatives=[words], speech_end_time=ended))
    def _clear(self): self.since = self.kind = self.last = None; self.talked = 0.0; self.shown = []
    def _hand_over(self):
        last, rest = self.last, self._sound(self.reach) if self.reach < self.past else None
        self._clear(); self.given = self.ears._session is not None; self._say(FINAL, *last)
        if rest: self.pieces.put_nowait((rest, self.ended, True))      # sound that gave no text yet (too slow, or it failed): once more, late rather than never
    def taken(self, text):
        """LiveKit has closed the caller's turn. commit_user_turn() may have taken our interim text: then it isn't handed over a second time."""
        self.given = False; text = _plain(text)
        upto = next((u for t, u in reversed(self.shown) if t and (' ' + text).endswith(' ' + t)), None)
        if upto is None: return
        kind, h, self.held = self.kind, self.held, None
        if h: h.cancel()
        self._clear()
        if self.speaking or self.past > upto: self.since, self.kind = upto, kind      # more was said since that text: it stays open
        if self.since is not None and not self.speaking: self.held = asyncio.create_task(self._whole(self.ended))
    def _state(self, text):
        try: return state(self.kind, text, self.ears.done)
        except Exception: log.exception('done[%r] failed; taken as not whole yet', self.kind); return 'hold'
    async def _whole(self, ended):
        """At a pause in the open answer. Cancelled when the caller goes on: the next pause sends this again and more."""
        w = failed = None; upto = self.past; once = dataclasses.replace(self.opts, max_retry=0)
        async def ask():
            nonlocal failed
            if self.last is None: return await self._ask(self._sound(self.since))      # nothing to fall back on: LiveKit's usual retries
            try: return await self._ask(self._sound(self.since), once)
            except Exception as e: failed = e; return await self._ask(self._sound(self.since), once)
        try: w = await asyncio.wait_for(ask(), None if self.last is None else max(1, ended + self.ears.hold[self.kind] - time.time())); failed = None      # with text in hand, never past the hold
        except Exception as e: failed = e
        if failed:
            if self.last is None: self._clear(); self.pieces.put_nowait(failed); return      # fails as StreamAdapter would
            log.warning('the recogniser failed or was too slow; going on with the text from the pause before'); self._emit_error(failed, recoverable=True)
        if w: self.last, self.reach = (w, self.last[1] if self.last and _plain(w.text) == _plain(self.last[0].text) else ended), upto
        if self.last and not failed: ended = self.last[1]      # a cough or a door, no new words: the hold goes on from the last word
        if self.last is None: return      # nothing in it yet: stays open for a moment, a lone "four" may be heard with what follows
        now = self._state(self.last[0].text)
        if now != 'complete' and not self.given:
            self.shown.append((_plain(self.last[0].text), upto if w else self.shown[-1][1] if self.shown else upto)); self._say(INTERIM, *self.last); self.ears._hush(); log.info('%s: %s', self.kind, 'not whole yet' if now == 'hold' else 'no digit yet')
            await asyncio.sleep(max(0, ended + (self.ears.hold[self.kind] if now == 'hold' else self.ears.keep) - time.time()))
        try: await asyncio.wait_for(self.pieces.join(), max(1, ended + self.ears.hold[self.kind] - time.time()))      # an ordinary answer before this one is still being recognised: it goes first
        except asyncio.TimeoutError: log.warning('an earlier answer is taking too long to recognise; this one goes ahead of it')
        self._hand_over()
    async def _stop(self):
        h, self.held = self.held, None
        if h: h.cancel(); await asyncio.gather(h, return_exceptions=True)
    async def _in_order(self):
        """Other answers: one piece after another, as StreamAdapter does it."""
        while (job := await self.pieces.get()) is not None:
            if isinstance(job, Exception): raise job
            try: w = await self._ask(job[0])
            except Exception as e:
                if len(job) < 3: raise
                w = None; log.warning('the end of an answer could not be recognised'); self._emit_error(e, recoverable=True)
            if w: self.given = self.ears._session is not None; self._say(FINAL, w, job[1])
            self.pieces.task_done()
    async def _listen(self, sound):
        async for x in self._input_ch:
            if isinstance(x, self._FlushSentinel): sound.flush(); continue
            self._keep(x); sound.push_frame(x)
        sound.end_input()
    async def _follow(self, sound):
        async for e in sound:
            self._place(e)
            if e.type == V.VADEventType.START_OF_SPEECH:
                self._event_ch.send_nowait(stt.SpeechEvent(stt.SpeechEventType.START_OF_SPEECH)); busy = self.held is not None and not self.held.done(); await self._stop(); self.speaking = True; self.began = self.at - e.speech_duration; quiet = self.at - self.past
                if quiet > OVER: self.given = False      # that turn is over even if nobody was told (StopResponse)
                if busy and self.since is not None and (quiet > OVER or time.time() - max(self.talked, self.last[1] if self.last else 0) > 2 * self.ears.hold[self.kind]):
                    if self.last: self._hand_over()      # new sound starts the recognition over, but not for ever: a slow one would lose the answer, noises would keep the agent silent
                    else: x = self._sound(self.since); self._clear(); self.pieces.put_nowait((x, self.ended, True))
                elif self.since is not None and self.last is None and quiet > OVER: self._clear()
                if self.since is None: self.since = max(self.past, self.at - e.speech_duration - LEAD)
            elif e.type == V.VADEventType.END_OF_SPEECH:
                ended = time.time() - e.silence_duration - e.inference_duration; self._event_ch.send_nowait(stt.SpeechEvent(type=stt.SpeechEventType.END_OF_SPEECH, speech_end_time=ended))
                await self._stop(); self.speaking, self.ended = False, ended; self.past = max(0, self.at - e.silence_duration + .1); self.kind = self.ears.kind or self.kind
                if not self.talked or self.past - self.began > NOISE: self.talked = ended
                if self.since is None: self.since = max(0, self.past - e.speech_duration - LEAD)
                if self.kind is None: self._clear(); self.pieces.put_nowait((e.frames, ended))
                elif self.at - self.since > LONGEST: x = self._sound(self.since); self._clear(); self.pieces.put_nowait((x, ended))      # all of it, once, and start afresh
                else: self.held = asyncio.create_task(self._whole(ended))
        if self.held: await asyncio.gather(self.held, return_exceptions=True)
        self.pieces.put_nowait(None)
    async def _run(self):
        sound = self.ears._vad.stream(); tasks = [asyncio.create_task(f) for f in (self._listen(sound), self._in_order(), self._follow(sound))]
        try: await asyncio.gather(*tasks)
        finally: await utils.aio.cancel_and_wait(*tasks); await self._stop(); await sound.aclose()
