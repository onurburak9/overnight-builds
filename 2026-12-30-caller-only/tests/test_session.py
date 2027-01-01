"""The drop-in inside a real AgentSession, in real time: a steady voice in the room (40 dB) and a caller 25 dB over it."""
import asyncio, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, pytest
from livekit import rtc
from livekit.agents import Agent, AgentSession
from calleronly import LoudVAD
from evals.live import Ear, Mic, Words
from evals.whole import Mouth, voice
from tests.test_gate import tone
from livekit.agents import vad
class Loud(vad.VAD):
    """A voice detector for made-up sound: anything but silence is a voice, with LiveKit's own timings."""
    def __init__(self): super().__init__(capabilities=vad.VADCapabilities(update_interval=.032))
    def stream(self): return LoudStream(self)
class LoudStream(vad.VADStream):
    async def _main_task(self):
        on = False; sp = si = 0.
        async for f in self._input_ch:
            if isinstance(f, self._FlushSentinel): continue
            v = bool(np.any(np.frombuffer(f.data, np.int16))); sp = sp + .032 if v or on else 0.; si = 0. if v else si + .032; K = dict(samples_index=0, timestamp=0, speech_duration=max(0., sp - si), silence_duration=si, frames=[f], probability=float(v), raw_accumulated_silence=si, raw_accumulated_speech=0. if si else sp)
            if not on and sp >= .05: on = True; self._event_ch.send_nowait(vad.VADEvent(type=vad.VADEventType.START_OF_SPEECH, speaking=True, **K))
            if on and si >= .25: on = False; sp = 0.; self._event_ch.send_nowait(vad.VADEvent(type=vad.VADEventType.END_OF_SPEECH, speaking=False, **K))
            self._event_ch.send_nowait(vad.VADEvent(type=vad.VADEventType.INFERENCE_DONE, speaking=on, **K))
def line(sec, room=40, caller=()):
    x = np.concatenate([tone(room, 16000) for _ in range(int(sec))]) if room else np.zeros(int(sec) * 16000, np.int16)
    for a, b in caller: x[int(a * 16000):int(b * 16000)] = tone(65, int(b * 16000) - int(a * 16000))
    return x
async def call(x, live, helper, sentences=1, at=1., sec=2.5):
    v = LoudVAD(Loud(), live=live); ear = Mouth(); s = AgentSession(vad=v, stt=Words(False), turn_handling={'turn_detection': 'vad', 'interruption': {'false_interruption_timeout': 1.}}, aec_warmup_duration=0); v.follow(s); s.input.audio = Mic(x); s.output.audio = ear; await s.start(Agent(instructions='')); await asyncio.sleep(at); out = []
    for _ in range(sentences):
        n = len(ear.stops); h = await v.say(s, 'one', audio=voice(sec)) if helper else s.say('one', audio=voice(sec)); done, left = await asyncio.wait([asyncio.ensure_future(h.wait_for_playout())], timeout=sec + 1.1); out.append((not left, [k for k, _ in ear.stops[n:] if k != 'resume'], h.allow_interruptions))
        if left: h.interrupt(force=True); ear.clear_buffer(); ear.paused = False
        await asyncio.sleep(.2)
    await asyncio.wait([asyncio.ensure_future(s.aclose())], timeout=3); return out, v
def both(*jobs):
    async def go(): return await asyncio.gather(*jobs)
    return asyncio.run(go())
def test_in_a_real_session():
    (plain, _), (gate, v), (cut, _), (early, _), (log, w), (quiet, _) = both(call(line(12), False, False), call(line(12), True, True, 2), call(line(12, caller=[(4.6, 6.)]), True, True, sec=4.5), call(line(12, caller=[(2.4, 4.)]), True, True), call(line(12), False, True), call(line(12, room=0), True, True))
    assert plain[0][0] is False                                          # as it comes: the sentence never gets out
    assert [g[0] for g in gate] == [True, True] and not any(g[1] for g in gate) and gate[0][2]      # with the gate both do, unbroken, and the caller may interrupt again
    assert cut[0][1]                                                     # a caller who speaks up stops it
    assert not early[0][1]                                               # KNOWN HOLE: in the first 2 s of the first sentence, half a second of caller is taken for the room
    assert log[0][0] is False and w.held > 0                             # log-only changes nothing, but counts
    assert quiet[0] == (True, [], True)                                  # and a quiet call is as it was

def test_say_keeps_what_the_agent_was_told_and_a_turn_that_is_open():
    async def go():
        v = LoudVAD(Loud(), live=True); s = AgentSession(vad=v, stt=Words(False), turn_handling={'turn_detection': 'vad'}, aec_warmup_duration=0); v.follow(s); s.input.audio = Mic(line(8)); s.output.audio = Mouth(); await s.start(Agent(instructions='')); wiped = []; s.clear_user_turn = lambda: wiped.append(1)
        a = await v.say(s, 'one', audio=voice(1.5), allow_interruptions=False); await a.wait_for_playout(); held = a.allow_interruptions; n = len(wiped); b = await v.say(s, 'two', audio=voice(1.5)); await b.wait_for_playout(); r = held, n, len(wiped), b.allow_interruptions
        await asyncio.wait([asyncio.ensure_future(s.aclose())], timeout=3); return r
    held, first, second, free = asyncio.run(go()); assert held is False and first == second == 1 and free is True      # the greeting clears what the room said; in the middle of a call the caller's words stay
