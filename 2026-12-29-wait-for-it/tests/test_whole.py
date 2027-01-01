"""waitfor/whole.py with LiveKit's own StreamAdapter beside it. The "recogniser" reads tones: a number 0-9 is 0.2 s at its own level, and a digit at the very
start of a recording is misheard, as a word cut from its neighbours is. Real AgentSession, real time, no model."""
import asyncio, os, sys, time, pytest; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from livekit import rtc
from livekit.agents import Agent, AgentSession, llm, stt, vad
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, NOT_GIVEN
from waitfor.whole import WholeAnswer
SR, NAMES = 16000, 'zero one two three four five six seven eight nine'.split()
WORD = {30: 'hello', 31: 'yes', 32: 'why'}      # levels above the digits
def tone(x): return np.full(int(.2 * SR), (x + 1) * 500, np.int16)
def talk(*parts):
    """Strings of digits or a word code, with seconds of silence between."""
    out = [np.zeros(int(.3 * SR), np.int16)]
    for p in parts: out += [np.zeros(int(p * SR), np.int16)] if isinstance(p, float) else [tone(p)] if isinstance(p, int) else [y for c in p for y in (tone(int(c)), np.zeros(320, np.int16))]
    return np.concatenate(out)
class Ears(stt.STT):
    def __init__(self, slow=.05, fail=()): super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False)); self.calls, self.slow, self.fail = [], slow, set(fail)
    async def _recognize_impl(self, buffer, *, language=NOT_GIVEN, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        x = np.frombuffer(buffer.data, np.int16); n = len(self.calls); self.calls.append(len(x) / buffer.sample_rate); await asyncio.sleep(self.slow)
        if n in self.fail: raise RuntimeError('recogniser down')
        out, was = [], 0; k = np.rint(x / 500).astype(int); edges = np.flatnonzero(np.diff(np.concatenate([[0], k, [0]])))
        for a, b in zip(edges, edges[1:]):
            if k[a] and b - a > .1 * SR: out.append(WORD.get(k[a] - 1) or NAMES[k[a] - 1])
        if out and out[0] == 'five' and len(out) < 4: out[0] = 'bye'
        return stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language='en', text=' '.join(out))])
class Level(vad.VAD):
    """Speech is anything that isn't silence; 0.25 s of silence ends it, like LiveKit's."""
    def __init__(self, late=0, clock=False): super().__init__(capabilities=vad.VADCapabilities(update_interval=.02)); self.late, self.clock = late, clock
    def stream(self): return LevelStream(self)
class LevelStream(vad.VADStream):
    async def _main_task(self):
        on, quiet, spoke, got, at, loop, out = False, 0., 0., [], 0., asyncio.get_running_loop(), self._event_ch
        def ev(k):
            e = vad.VADEvent(type=k, samples_index=0, timestamp=at if self._vad.clock else 0, speech_duration=spoke, silence_duration=quiet, frames=list(got), speaking=on, inference_duration=self._vad.late)
            loop.call_later(self._vad.late, lambda: out.closed or out.send_nowait(e)) if self._vad.late else out.send_nowait(e)
        async for f in self._input_ch:
            if isinstance(f, self._FlushSentinel): continue
            loud = np.frombuffer(f.data, np.int16).any(); at += f.duration
            if on or loud: got.append(f)
            if loud:
                quiet = 0.; spoke += f.duration
                if not on: on = True; ev(vad.VADEventType.START_OF_SPEECH)
            elif on:
                quiet += f.duration
                if quiet >= .25: on = False; ev(vad.VADEventType.END_OF_SPEECH); got, spoke, quiet = [], 0., 0.
            ev(vad.VADEventType.INFERENCE_DONE)
from livekit.agents.voice import io
class Line(io.AudioInput):
    def __init__(self, x): super().__init__(label='line'); self.x, self.i, self.t0 = x, 0, None
    async def __anext__(self):
        self.t0 = self.t0 or time.time(); await asyncio.sleep(max(0, self.t0 + (self.i + 1) * .02 - time.time()))
        f = self.x[self.i * 320:(self.i + 1) * 320]; self.i += 1; return rtc.AudioFrame(np.pad(f, (0, 320 - len(f))).tobytes(), SR, 1, 320)
class Quiet(Agent):
    def __init__(self): super().__init__(instructions=''); self.turns = []
    async def on_user_turn_completed(self, ctx, new_message): self.turns.append((time.time(), new_message.text_content)); self.session._conversation_item_added(new_message)      # LiveKit does this when there is an LLM
def call(x, ask='What is your phone number?', whole=True, after=1.5, ears=None, during=None, turn=.5, v=None, **kw):
    """-> what the agent was given: [(seconds after the last sound, text)], the recogniser, the session's events"""
    async def main():
        nonlocal v; ear = ears or Ears(); v = v or Level(); w = WholeAnswer(stt=ear, vad=v, **kw) if whole else stt.StreamAdapter(stt=ear, vad=v); line = Line(x); a = Quiet(); heard = []; bad = []
        s = AgentSession(stt=w, vad=v, turn_handling={'turn_detection': 'vad', 'endpointing': {'min_delay': turn, 'max_delay': turn}}); s.input.audio = line
        if whole: w.follow(s)
        s.on('user_input_transcribed', lambda e: heard.append((e.is_final, e.transcript))); s.on('error', lambda e: bad.append(e))
        await s.start(a)
        if ask: s._conversation_item_added(llm.ChatMessage(role='assistant', content=[ask]))
        job = asyncio.create_task(during(s, w, line)) if during else None
        await asyncio.sleep(len(x) / SR + after); 
        if job: await job
        await s.aclose(); end = line.t0 + len(x) / SR; return [(t - end, y) for t, y in a.turns], ear, heard, bad
    return asyncio.run(main())
def said(d): return ' '.join(NAMES[int(c)] for c in d)
def test_pieces_go_wrong_and_the_whole_does_not():
    x = talk('4255', .8, '55', .8, '7561')
    (t, y), = call(x)[0]; assert y == said('4255557561') and .4 < t < .8      # LiveKit's own 0.5 s: no extra wait once it is whole
    assert [y for _, y in call(x, whole=False)[0]] == [said('4255'), 'bye five', said('7561')]
def test_the_agent_gets_the_text_once_and_interims_before():
    t, _, heard, _ = call(talk('4255', .6, '55', .6, '7561')); assert len(t) == 1 and [h for h in heard if h[0]] == [(True, said('4255557561'))] and (False, said('425555')) in heard
def test_half_a_number_waits_for_the_hold_then_goes():
    (t, y), = call(talk('425', .4, '5557'), hold=2.0, after=2.6)[0]; assert y == said('4255557') and 1.9 < t < 2.4
def test_other_questions_are_as_before():
    x = talk('55', .8, '7561'); a, b = call(x, ask='How many cards do you have?'), call(x, whole=False); assert [y for _, y in a[0]] == [y for _, y in b[0]] == ['bye five', said('7561')] and a[1].calls == b[1].calls
def test_no_digit_yet_is_answered_after_keep():
    (t, y), = call(talk(32), after=1.4)[0]; assert y == 'why' and .75 < t < 1.1
def test_words_before_the_number_are_not_said_twice():
    t = call(talk(31, .4, '4255', .6, '557561'))[0]; assert [y for _, y in t] == ['yes ' + said('4255557561')]
def test_going_on_after_a_whole_number_adds_only_the_new_part():
    t = call(talk('4255557561', .4, 31))[0]; assert [y for _, y in t] == [said('4255557561') + ' yes']
def test_one_failure_is_tried_again_and_loses_nothing():
    t, _, _, bad = call(talk('425', .5, '5557561'), ears=Ears(fail=[1]), hold=1.5); assert [y for _, y in t] == [said('4255557561')]
def test_two_failures_go_on_with_what_there_was_and_say_so():
    t, _, _, bad = call(talk('425', .5, '5557561'), ears=Ears(fail=[1, 2]), hold=1.5, after=3.2); assert [y for _, y in t] == [said('425'), said('5557561')] and bad and all(getattr(b.error, 'recoverable', False) for b in bad[-1:])
def test_failure_on_the_first_piece_is_reported_like_streamadapter():
    a, b = [call(talk('425'), ears=Ears(fail=range(9)), whole=w)[3] for w in (True, False)]; assert len(a) == len(b) and a and b
def test_speech_during_recognition_starts_it_over():
    t, ear, _, _ = call(talk('425', .4, '555', .4, '7561'), ears=Ears(slow=.4), after=2); assert [y for _, y in t] == [said('4255557561')]
def test_asking_and_leaving_it():
    async def f(s, w, line):
        with w.asking('phone number'): await asyncio.sleep(1.7)
    t = call(talk('425', .6, '555', .6, '7561'), ask=None, during=f, after=2)[0]; assert [y for _, y in t] == [said('4255557561')]      # the block closed mid-number: still one text
    with pytest.raises(KeyError): WholeAnswer(stt=Ears(), vad=Level()).asking('birthday').__enter__()
def test_too_long_is_handed_over(monkeypatch):
    import waitfor.whole as W; monkeypatch.setattr(W, 'LONGEST', 2.0); t = call(talk('4255', .4, '555', .4, '12'), after=3.5)[0]; assert ' '.join(y for _, y in t) == said('425555512')      # nothing lost, nothing twice
def test_unfollow_and_close():
    async def main():
        s = AgentSession(); w = WholeAnswer(stt=Ears(), vad=Level()); w.follow(s); w.follow(s); await s.start(Agent(instructions='')); s._conversation_item_added(llm.ChatMessage(role='assistant', content=['Your address, please?'])); await asyncio.sleep(0); k = w.kind; await w.aclose(); await s.aclose()
        return k, len(s._events.get('conversation_item_added', ()))
    assert asyncio.run(main()) == ('address', 0)
def test_after_keep_the_rest_is_on_livekits_own_wait():
    """The known limit: text that was handed over can't be taken back, so in a turn that is still open half a number after it isn't held."""
    t = call(talk(31, 1.0, '4255', 1.2, '557561'), after=3.5, turn=2.6)[0]; assert [y for _, y in t] == ['yes ' + said('4255557561')]
    t = call(talk(31, 1.0, '4255', 1.2, '557561'), after=3.5)[0]; assert [y for _, y in t] == ['yes', said('4255557561')]      # LiveKit had ended the turn after "yes": the number is a new one and held
# ---- found by an outside reader, most with a slow recogniser
def texts(*a, **k): return [y for _, y in call(*a, **k)[0] if y]      # 1.8.0 makes an empty turn of clear_user_turn()
def test_commit_user_turn_takes_it_once():
    async def f(s, w, line): await asyncio.sleep(1.8); await s.commit_user_turn(transcript_timeout=.3)
    assert texts(talk('4255'), during=f, after=4) == [said('4255')]
@pytest.mark.parametrize('slow', [.05, .3, 1.0])
def test_the_limit_loses_nothing(monkeypatch, slow):
    import waitfor.whole as W; monkeypatch.setattr(W, 'LONGEST', 2.0); assert ' '.join(texts(talk('4255', .4, '678', .4, '1234'), ears=Ears(slow=slow), after=5)) == said('42556781234')
def test_question_over_while_the_first_piece_is_still_being_recognised():
    async def f(s, w, line):
        with w.asking('phone number'): await asyncio.sleep(1.5)
    assert texts(talk('4255', .4, '678'), ask=None, during=f, ears=Ears(slow=.5), after=4.5) == [said('4255678')]
def test_a_done_that_raises_holds():
    def d(t): raise ValueError
    assert texts(talk('4255'), done={'phone number': d}, hold=1.0, after=2.5) == [said('4255')]
def test_question_added_after_the_first_words():
    """The caller talked over the question, so LiveKit adds it to the history after the first final: the rest must not be held back."""
    async def f(s, w, line):
        got = asyncio.Event(); s.on('user_input_transcribed', lambda e: e.is_final and got.set()); w.kind = 'phone number'; await got.wait(); s._conversation_item_added(llm.ChatMessage(role='assistant', content=['What is your phone number, in case'], interrupted=True))
    assert texts(talk(31, 1.0, '4255', .6, '782', .6, '461'), ask=None, during=f, after=3, turn=2.4) == ['yes ' + said('4255782461')]
def test_stop_response_then_a_number(monkeypatch):
    from livekit.agents import StopResponse
    async def stop(self, ctx, new_message): self.turns.append((time.time(), new_message.text_content)); raise StopResponse
    monkeypatch.setattr(Quiet, 'on_user_turn_completed', stop); assert texts(talk(31, 3.8, '4255', 1.2, '557561'), after=2) == ['yes', said('4255557561')]
def test_a_lone_first_digit_that_comes_back_empty_is_sent_again():
    class Deaf(Ears):
        async def _recognize_impl(self, b, **k):
            r = await super()._recognize_impl(b, **k); a = r.alternatives[0]; a.text = a.text if ' ' in a.text else ''; return r
    assert texts(talk('4', .5, '255557561'), ears=Deaf()) == [said('4255557561')]
def test_clear_user_turn_starts_clean():
    async def f(s, w, line): await asyncio.sleep(1.9); s.clear_user_turn()
    assert texts(talk(31, 1.6, '4255', 1.2, '557561'), during=f, after=2, turn=1.5) == [said('4255557561')]
def test_closing_in_a_hold_loses_nothing_and_says_it_once():
    got = []
    async def f(s, w, line): s.on('conversation_item_added', lambda e: got.append(e.item.text_content) if e.item.role == 'user' else None); await asyncio.sleep(1.9); await s.aclose()
    call(talk('4255'), during=f); assert got == [said('4255')]
def test_slow_recogniser_every_pause():
    for slow in (.2, .6): assert texts(talk('42', .4, '55', .5, '55', .7, '75', 1.0, '61'), ears=Ears(slow=slow), after=2.5) == [said('4255557561')]
def test_a_next_question_cut_off_early_is_not_the_old_one():
    async def f(s, w, line): await asyncio.sleep(3.6); s._conversation_item_added(llm.ChatMessage(role='assistant', content=['Thanks. And how many cards do'], interrupted=True))
    t = call(talk('4255557561', 1.6, '2'), during=f, after=1.5)[0]; assert [y for _, y in t] == [said('4255557561'), 'two']
def test_say_that_again_brings_the_question_back():
    async def f(s, w, line): await asyncio.sleep(3.3); s._conversation_item_added(llm.ChatMessage(role='assistant', content=['Sorry, could you repeat that?']))
    assert texts(talk('4255557561', 1.6, '4255', 1.0, '557561'), during=f) == [said('4255557561')] * 2
def test_handoff_between_two_numbers():
    second = Quiet()
    async def f(s, w, line):
        await asyncio.sleep(3.2); s.update_agent(second); await asyncio.sleep(.3); s._conversation_item_added(llm.ChatMessage(role='assistant', content=['And your zip code?']))
    first = texts(talk('4255557561', 1.6, '400', 1.0, '46'), during=f, after=2); assert first == [said('4255557561')] and [y for _, y in second.turns] == [said('40046')]
def test_handoff_in_the_middle_of_a_number():
    """The new agent gets the rest or all of it, never a part twice."""
    second = Quiet()
    async def f(s, w, line): await asyncio.sleep(1.7); s.update_agent(second)
    first = texts(talk('4255', 1.0, '782461'), during=f, after=4); got = ' '.join(first + [y for _, y in second.turns]).split(); assert got == said('4255782461').split(), (first, second.turns)
# ---- found by a second reader
def test_commit_while_newer_words_are_still_being_recognised():
    class Late(Ears):
        async def _recognize_impl(self, b, **k): self.slow = 1.5 if self.calls else .05; return await super()._recognize_impl(b, **k)
    async def f(s, w, line): await asyncio.sleep(2.6); await s.commit_user_turn(transcript_timeout=.2)
    assert ' '.join(texts(talk('425', .6, '4782'), during=f, ears=Late(), after=5)) == said('4254782')
def test_commit_with_a_hook_that_tidies_the_text(monkeypatch):
    async def tidy(self, ctx, new_message): self.turns.append((time.time(), new_message.text_content)); new_message.content = [new_message.text_content.upper() + '.']; self.session._conversation_item_added(new_message)
    monkeypatch.setattr(Quiet, 'on_user_turn_completed', tidy)
    async def f(s, w, line): await asyncio.sleep(1.8); await s.commit_user_turn(transcript_timeout=.3)
    assert texts(talk('4255'), during=f, after=4) == [said('4255')]
def test_commit_with_a_slow_hook_while_the_caller_goes_on(monkeypatch):
    async def slow(self, ctx, new_message): self.turns.append((time.time(), new_message.text_content)); await asyncio.sleep(1.2); self.session._conversation_item_added(new_message)
    monkeypatch.setattr(Quiet, 'on_user_turn_completed', slow)
    async def f(s, w, line): await asyncio.sleep(1.7); await s.commit_user_turn(transcript_timeout=.1)
    assert ' '.join(texts(talk('4255', 1.0, '478'), during=f, after=5)) == said('4255478')
def test_a_recogniser_that_hangs_never_outlasts_the_hold():
    class Hang(Ears):
        async def _recognize_impl(self, b, **k): self.slow = 30 if self.calls else .05; return await super()._recognize_impl(b, **k)
    (t, y), = call(talk('425', .5, '4782'), ears=Hang(), hold=2.0, after=3.5)[0]; assert y == said('425') and t < 2.6
# ---- order
class Uneven(Ears):
    """The first recognition is slow, the others are quick."""
    def __init__(self, first, **k): super().__init__(**k); self.first = first
    async def _recognize_impl(self, b, **k): self.slow = .05 if self.calls else self.first; return await super()._recognize_impl(b, **k)
def finals(ears, **k):
    """An ordinary "yes", then the phone question, then a whole number: the texts in the order LiveKit got them."""
    async def f(s, w, line): await asyncio.sleep(1.2); s._conversation_item_added(llm.ChatMessage(role='assistant', content=['What is your phone number?']))
    return [t for final, t in call(talk(31, .9, '4255557561'), ask='How are you?', during=f, ears=ears, **k)[2] if final]
def test_a_slow_ordinary_answer_still_comes_before_the_number(): assert finals(Uneven(5.0), after=4) == ['yes', said('4255557561')]
def test_a_hung_ordinary_answer_does_not_hold_the_number_back_for_ever():
    assert finals(Uneven(30), hold=2.0, after=3) == [said('4255557561')]
# ---- found by a third reader
@pytest.mark.parametrize('late', [0, .4, .8, 1.2])
def test_a_voice_detector_that_runs_behind_cuts_nothing_off(late):
    t = call(talk('4255557561'), v=Level(late, True), after=late + 2.4)[0]; assert [y for _, y in t] == [said('4255557561')] and t[0][0] < late + 1
    assert texts(talk('4255', .6, '55', .6, '7561', 2.0, '12'), v=Level(late, True), after=late + 4) == [said('4255557561'), 'one two']
def test_the_newest_words_come_late_rather_than_never():
    class Late(Ears):
        async def _recognize_impl(self, b, **k): self.slow = 3.2 if len(self.calls) == 1 else .05; return await super()._recognize_impl(b, **k)
    t = call(talk('425', .5, '5557561'), ears=Late(), hold=2.0, after=4.5)[0]; assert [y for _, y in t] == [said('425'), said('5557561')] and t[0][0] < 2.7
def test_when_the_rest_fails_too_the_call_goes_on():
    t, _, _, bad = call(talk('425', .5, '5557561', 5.0, 31), ears=Ears(fail=(1, 2, 3)), hold=1.0, after=3); assert [y for _, y in t][:1] == [said('425')] and t[-1][1] == 'yes' and all(getattr(b.error, 'recoverable', False) for b in bad)
@pytest.mark.parametrize('wait', [.3, 2.0])
def test_commit_and_stop_response_says_it_once(monkeypatch, wait):
    from livekit.agents import StopResponse
    async def stop(self, ctx, new_message): self.turns.append((time.time(), new_message.text_content)); raise StopResponse
    monkeypatch.setattr(Quiet, 'on_user_turn_completed', stop)
    async def f(s, w, line): await asyncio.sleep(1.45); await s.commit_user_turn(transcript_timeout=wait)
    assert texts(talk('4255'), during=f, after=4) == [said('4255')]
def test_commit_with_a_hook_that_rewrites_everything(monkeypatch):
    async def other(self, ctx, new_message): self.turns.append((time.time(), new_message.text_content)); new_message.content = ['(number withheld)']; self.session._conversation_item_added(new_message)
    monkeypatch.setattr(Quiet, 'on_user_turn_completed', other)
    async def f(s, w, line): await asyncio.sleep(1.8); await s.commit_user_turn(transcript_timeout=.3)
    assert texts(talk('4255'), during=f, after=4) == [said('4255')]
def test_noises_do_not_start_the_hold_again():
    click = np.full(int(.06 * SR), 4000, np.int16); x = np.concatenate([talk('425')] + [y for _ in range(4) for y in (np.zeros(int(1.2 * SR), np.int16), click)])
    (t, y), = call(x, hold=2.0, after=1)[0]; assert y == said('425') and -5 < t - .3 < -1.8      # 2 s after the digits, not after the last of four clicks
def test_noises_do_not_keep_a_slow_recogniser_from_ever_finishing():
    click = np.full(int(.1 * SR), 4000, np.int16)
    for first, pause in (('425', 1.3), ('4255557561', .7)):      # with text in hand, and with none yet
        x = np.concatenate([talk(first, pause)] + [y for _ in range(13) for y in (click, np.zeros(int(.9 * SR), np.int16))])
        (t, y), = call(x, after=3, ears=Ears(slow=.8))[0]; assert y == said(first) and t < -3      # it was 0.2: after the last of the noises
def test_a_slow_first_piece_is_not_thrown_away_when_the_caller_speaks_again():
    ear = Uneven(6.0); got = texts(talk('4255', 4.0, '557561'), after=8, ears=ear); assert ' '.join(got) == said('4255557561')
class Out(io.AudioOutput):
    """A loudspeaker that can pause, with a diary."""
    def __init__(self): super().__init__(label='out', capabilities=io.AudioOutputCapabilities(pause=True), sample_rate=SR); self.log, self.n, self.playing, self.job, self.go = [], 0., False, None, asyncio.Event(); self.go.set()
    async def capture_frame(self, f):
        await super().capture_frame(f); self.n += f.duration
        if not self.playing: self.playing = True; self.on_playback_started(created_at=time.time())
    def flush(self): super().flush(); self.job = asyncio.create_task(self.play()) if self.n else None
    async def play(self):
        d = 0.
        while d < self.n: await self.go.wait(); await asyncio.sleep(.02); d += .02
        self.n, self.playing = 0., False; self.on_playback_finished(playback_position=d, interrupted=False)
    def clear_buffer(self):
        if self.job and not self.job.done(): self.job.cancel(); self.n, self.playing = 0., False; self.log.append('stopped'); self.go.set(); self.on_playback_finished(playback_position=1, interrupted=True)
    def pause(self): super().pause(); self.go.clear(); self.log.append('paused')
    def resume(self): super().resume(); self.go.set(); self.log.append('talks on')
def test_the_agent_does_not_talk_on_in_a_pause():
    """The caller answers over the question and pauses for longer than LiveKit's false_interruption_timeout (2 s)."""
    got = []
    async def f(s, w, line):
        out = s.output.audio = Out()
        async def snd():
            for _ in range(500): yield rtc.AudioFrame(np.ones(320, np.int16).tobytes(), SR, 1, 320)
        with w.asking('phone number'): s.say('What is your phone number, with the area code first?', audio=snd()); await asyncio.sleep(8.5); got.extend(out.log)
    assert texts(talk(3.7, '425', 2.6, '5557561'), ask=None, during=f, after=2) == [said('4255557561')] and 'stopped' in got and 'talks on' not in got[got.index('paused'):got.index('stopped')], got
