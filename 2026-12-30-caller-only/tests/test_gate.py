import asyncio, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, pytest
from livekit import rtc
from livekit.agents import inference, vad
from calleronly import Bar, LoudVAD
R = np.random.default_rng(0)
def tone(db, n=512): x = R.standard_normal(n); return (x / x.std() * 10 ** (db / 20)).astype(np.int16)
def feed(b, db, state, voiced, n): return [b.step(db, state, voiced) for _ in range(n)]
def test_nothing_known_lets_everything_through():
    b = Bar(); assert b.level() is None and b.step(20, 'speaking', True)
def test_room_is_learned_and_the_caller_is_louder():
    b = Bar(); feed(b, 40, 'listening', True, 8); feed(b, 40, 'speaking', True, 60); assert 48 < b.level() < 50; assert not any(feed(b, 40, 'speaking', True, 6)[5:]); assert b.step(55, 'speaking', True)
def test_the_room_is_known_after_two_thirds_of_a_second():
    b = Bar(); feed(b, 40, 'speaking', True, 19); assert b.level() is None; feed(b, 40, 'speaking', True, 1); assert b.level() is not None
def test_a_caller_who_speaks_over_the_first_sentence_is_not_taken_for_the_room():
    b = Bar(); feed(b, 20, 'speaking', False, 60); assert all(feed(b, 60, 'speaking', True, 16)); assert all(feed(b, 60, 'paused', True, 100))      # 0.5 s stops the agent, and then nothing more is learned
def test_one_interruption_does_not_pass_for_the_room():
    b = Bar(); feed(b, 20, 'speaking', False, 150); feed(b, 60, 'speaking', True, 30); assert b.level() < 35 and b.step(60, 'speaking', True)
def test_caller_alone_sets_a_floor():
    b = Bar(); feed(b, 60, 'listening', True, 40); assert 41 < b.level() < 43
def test_the_moment_before_the_agent_speaks_counts_as_room():
    b = Bar(); feed(b, 40, 'thinking', True, 30); assert b.level() is not None
def test_a_pause_finishes_the_lesson_and_no_more():
    b = Bar(); feed(b, 40, 'speaking', True, 16); feed(b, 40, 'paused', True, 20); assert b.level() is not None and len(b.room) == 20
    b = Bar(); feed(b, 20, 'speaking', False, 60); feed(b, 60, 'paused', True, 200); assert b.level() < 30          # a caller who goes on talking doesn't raise the bar
def test_waiting_for_quiet_teaches_the_room_until_the_agent_has_spoken():
    b = Bar(); feed(b, 60, 'waiting', True, 30); assert b.level() == 69; feed(b, 40, 'speaking', True, 40); assert b.level() == 49
def test_a_quieter_caller_is_never_shut_out_for_good():
    b = Bar(); feed(b, 50, 'speaking', True, 200); assert b.level('listening') is not None
    r = feed(b, 48, 'listening', True, 200); assert not r[30] and r[160] and all(r[160:])
    feed(b, 50, 'speaking', True, 10); assert not b.step(50, 'speaking', True)      # and the agent's next sentence is guarded again
def test_a_quiet_word_end_is_kept_in_the_callers_turn():
    b = Bar(); feed(b, 40, 'speaking', True, 200); feed(b, 60, 'listening', True, 3); assert all(feed(b, 45, 'listening', True, 20)) and not all(feed(b, 45, 'listening', True, 5))
class Fake(vad.VAD):
    """Voice when the frame is loud enough to be anything at all."""
    def __init__(self): super().__init__(capabilities=vad.VADCapabilities(update_interval=.032)); self.got = []; self.n = 0
    def stream(self): self.n += 1; return FakeStream(self, self.n == 1)
class FakeStream(vad.VADStream):
    def __init__(self, v, first): self.v, self.first = v, first; super().__init__(v)
    async def _main_task(self):
        async for f in self._input_ch:
            if isinstance(f, self._FlushSentinel): continue
            x = np.frombuffer(f.data, np.int16); self.first and self.v.got.append(x.copy()); self._event_ch.send_nowait(vad.VADEvent(type=vad.VADEventType.INFERENCE_DONE, samples_index=0, timestamp=0, speech_duration=0, silence_duration=0, probability=float(abs(x).max() > 0)))
async def run(v, parts, rate=24000, ms=50):
    s = v.stream()
    for agent, x in parts:
        v.state = 'speaking' if agent else 'listening'; n = rate * ms // 1000
        for i in range(0, len(x) - n + 1, n): s.push_frame(rtc.AudioFrame(x[i:i + n].tobytes(), rate, 1, n)); await asyncio.sleep(.001)
        await asyncio.sleep(.05)
    s.end_input(); ev = [e async for e in s]; await s.aclose(); return ev
@pytest.mark.parametrize('live', [False, True])
@pytest.mark.parametrize('rate,ms', [(8000, 20), (16000, 10), (24000, 50), (48000, 50)])
def test_only_live_holds_back_and_no_sample_is_lost(live, rate, ms):
    f = Fake(); v = LoudVAD(f, live=live); x = tone(40, rate * 4); ev = asyncio.run(run(v, [(True, x)], rate, ms)); got = np.concatenate(f.got)
    assert len(got) >= len(x) - rate * 32 // 1000 - 1 and len(ev) == len(f.got); assert v.held > 1
    if live: assert (got[-rate:] == 0).all()
    else: assert (got == x[:len(got)]).all()
def test_wraps_the_real_detector():
    v = LoudVAD(inference.VAD(), live=True); ev = asyncio.run(run(v, [(True, tone(40, 24000 * 2))])); assert sum(e.type == vad.VADEventType.INFERENCE_DONE for e in ev) >= 58

async def hushed(v, x, plan, ms=50):
    """x through hush; plan: [(from second, state)]"""
    n = 16 * ms
    async def src():
        for i in range(0, len(x) - n + 1, n): v.state = [s for t, s in plan if t <= i / 16000][-1]; yield rtc.AudioFrame(x[i:i + n].tobytes(), 16000, 1, n)
    return np.concatenate([np.frombuffer(f.data, np.int16) async for f in v.hush(src())])
def gate_for(live=True): v = LoudVAD(Fake(), live=live); feed(v.bar, 40, 'speaking', True, 100); return v
def test_hush_hands_over_the_callers_first_words_when_the_agent_is_stopped():
    x = np.concatenate([tone(40, 48000), tone(62, 16000)]); y = asyncio.run(hushed(gate_for(), x, [(0, 'speaking'), (3.5, 'paused')])); assert len(y) >= len(x) - 512
    assert (y[:29000] == 0).all() and (y[48000:] == x[48000:len(y)]).all()
def test_hush_keeps_the_room_out_when_the_agent_just_finishes():
    x = np.concatenate([tone(40, 48000), tone(62, 4800), tone(40, 16000)]); y = asyncio.run(hushed(gate_for(), x, [(0, 'speaking'), (3.3, 'listening')])); assert (y[:29000] == 0).all() and (y[48200:] == x[48200:len(y)]).all()       # a short yes at the very end gets through
def test_hush_leaves_the_callers_turn_and_log_only_alone():
    x = tone(40, 32000); assert (asyncio.run(hushed(gate_for(), x, [(0, 'listening')])) == x[:31744]).all(); assert (asyncio.run(hushed(gate_for(False), x, [(0, 'speaking')])) == x).all()
def test_hush_lets_a_short_word_over_the_agent_through():
    x = np.concatenate([tone(40, 48000), tone(62, 5120), tone(40, 48000)]); y = asyncio.run(hushed(gate_for(), x, [(0, 'speaking')])); assert (y[48000:53120] == x[48000:53120]).all() and (y[:20000] == 0).all() and (y[60000:len(x) - 32000] == 0).all()
def test_hush_can_silence_the_room_in_the_callers_turn_and_gives_back_the_soft_start():
    x = np.concatenate([tone(40, 32000), tone(62, 16000), tone(40, 32000)]); v = gate_for()
    async def src():
        for i in range(0, len(x), 800): yield rtc.AudioFrame(x[i:i + 800].tobytes(), 16000, 1, 800)
    async def go(): return np.concatenate([np.frombuffer(f.data, np.int16) async for f in v.hush(src(), turn=True)])
    v.state = 'listening'; y = asyncio.run(go()); k = len(y) - len(x) // 512 * 512; assert 4000 < k <= 5120             # the third of a second before the caller is sent again
    assert (y[:31000] == 0).all() and (y[32256 - 512 + k:32000 + k + 16000] == x[32256 - 512:48000]).all() and (y[-16000:] == 0).all()

def test_a_caller_who_talks_through_a_tool_call_is_not_the_room():
    b = Bar(); feed(b, 30, 'speaking', False, 150); feed(b, 60, 'thinking', True, 90); assert b.level() < 45 and b.step(60, 'speaking', True)
def test_one_shout_does_not_raise_the_floor_for_good():
    b = Bar(); feed(b, 80, 'listening', True, 31); assert b.level() == 62; feed(b, 60, 'listening', True, 1000); assert b.level() == 42
def test_hush_can_end_the_callers_line_for_a_tv():
    """Quiet room voice, caller, room again: all untouched until a second after the caller's last loud sound, then silence, and back in full when they speak up."""
    x = np.concatenate([tone(40, 32000), tone(62, 16000), tone(40, 48000), tone(62, 16000)])
    async def go():
        v = gate_for(); v.state = 'listening'
        async def src():
            for i in range(0, len(x), 800): yield rtc.AudioFrame(x[i:i + 800].tobytes(), 16000, 1, len(x[i:i + 800]))
        return np.concatenate([np.frombuffer(f.data, np.int16) async for f in v.hush(src(), turn='end')])
    y = asyncio.run(go()); assert (y[:64000] == x[:64000]).all(); assert (y[65000:95700] == 0).all(); assert (y[-15000:] == x[-15000 - (len(x) % 512):len(x) - len(x) % 512]).all()
def test_hush_gives_the_recogniser_its_silence_as_soon_as_the_agent_speaks():
    x = np.concatenate([tone(62, 16000), tone(40, 16000)]); y = asyncio.run(hushed(gate_for(), x, [(0, 'listening'), (1, 'speaking')])); assert (y[:15500] == x[:15500]).all() and (y[16896:34800] == 0).all() and len(y) > len(x) + 16000      # what is left at the end of the line is handed over by the usual rule
