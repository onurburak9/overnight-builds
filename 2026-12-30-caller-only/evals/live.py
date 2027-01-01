"""The gate in a real AgentSession, in real time: a call with a TV in it, the agent speaks three sentences of 6 s. Who stops it: the voice detector, or the words?
LiveKit cuts the agent off for ANY finished transcript too (on_final_transcript), whatever the voice detector thinks, so both roads are tried.
usage: live.py MIX_DIR SPLIT N"""
import asyncio, json, sys, time; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np
from livekit import rtc
from livekit.agents import Agent, AgentSession, inference, stt, DEFAULT_API_CONNECT_OPTIONS
from livekit.agents.voice import io
from calleronly import LoudVAD
class Mic(io.AudioInput):
    def __init__(self, x): super().__init__(label='mic'); self.x, self.i, self.t = x, 0, None
    async def __anext__(self):
        self.t = self.t or time.time(); a = self.i * 800; self.i += 1
        if a + 800 > len(self.x): await asyncio.sleep(3600)
        await asyncio.sleep(max(0, self.t + self.i * .05 - time.time())); return rtc.AudioFrame(self.x[a:a + 800].tobytes(), 16000, 1, 800)
class Ear(io.AudioOutput):
    """Plays in real time, can pause; notes when it was stopped."""
    def __init__(self): super().__init__(label='ear', capabilities=io.AudioOutputCapabilities(pause=True), sample_rate=24000); self.have = self.pos = 0.; self.paused = False; self.stops = []; self.task = None; self.ended = False; self.cut = False
    async def capture_frame(self, f):
        await super().capture_frame(f)
        if self.task is None: self.have = self.pos = 0.; self.ended = self.cut = False; self.task = asyncio.create_task(self.play()); self.on_playback_started(created_at=time.time())
        self.have += f.duration
    async def play(self):
        while not self.cut and not (self.ended and self.pos >= self.have):
            await asyncio.sleep(.02)
            if not self.paused: self.pos = min(self.have, self.pos + .02)
        self.task = None; self.on_playback_finished(playback_position=self.pos, interrupted=self.cut)
    def flush(self): super().flush(); self.ended = True
    def clear_buffer(self):
        if self.task: self.stops.append(('cut', time.time())); self.cut = True
    def pause(self): super().pause(); self.stops.append(('pause', time.time())); self.paused = True
    def resume(self): super().resume(); self.stops.append(('resume', time.time())); self.paused = False
class Words(stt.STT):
    """A recogniser that writes the TV down: one finished line every 2.5 s, if it was given a second of sound."""
    def __init__(self, on): super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=False)); self.write = on
    async def _recognize_impl(self, *a, **k): raise NotImplementedError
    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS): return Lines(self, conn_options)
class Lines(stt.RecognizeStream):
    def __init__(self, s, c): super().__init__(stt=s, conn_options=c); self.s = s
    async def _run(self):
        t = loud = 0; k = 1
        async for f in self._input_ch:
            if isinstance(f, self._FlushSentinel): continue
            t += f.duration
            loud += f.duration if np.frombuffer(f.data, np.int16).astype(float).std() > 20 else 0
            if self.s.write and loud > 1 and t > 2.5 * k: k = int(t / 2.5) + 1; loud = 0; self._event_ch.send_nowait(stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language='en', text='and now the weather')]))
async def talk():
    for _ in range(120): yield rtc.AudioFrame(bytes(2400), 24000, 1, 1200)
class Hushed(Agent):
    def stt_node(self, audio, settings): return Agent.default.stt_node(self, self.session.vad.hush(audio), settings)
async def one(x, live, words):
    v = LoudVAD(inference.VAD(), live=live); ear = Ear(); s = AgentSession(vad=v, stt=Words(words), turn_handling={'turn_detection': 'vad'}, aec_warmup_duration=0); v.follow(s); s.input.audio = Mic(x); s.output.audio = ear; await s.start((Hushed if live else Agent)(instructions='')); out = []
    for _ in range(3):
        n = len(ear.stops); h = s.say('one two three', audio=talk()); w = await asyncio.wait([asyncio.ensure_future(h.wait_for_playout())], timeout=9); e = [k for k, _ in ear.stops[n:]]
        if w[1]: e.append('stuck'); h.interrupt(force=True); ear.clear_buffer(); ear.paused = False
        out.append(next((k for k in ('stuck', 'cut', 'pause') if k in e), 'fine')); await asyncio.sleep(.3)
    await asyncio.wait([asyncio.ensure_future(s.aclose())], timeout=3); return out
async def main():
    d, sp, n = sys.argv[1], sys.argv[2], int(sys.argv[3]); S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] == sp and s['kind'] == 'tv' and s['down'] >= 12 and s['dur'] > 30][:n]; J = [(s, l, w) for s in S for l in (False, True) for w in (False, True)]
    async def go(s, l, w): return await one(np.load(f"{d}/{s['id']}.npz")['bed'][:16000 * 28], l, w)
    R = await asyncio.wait_for(asyncio.gather(*[go(*j) for j in J]), 55)
    for l in (False, True):
        for w in (False, True): r = [x for (_, a, b), x in zip(J, R) if a == l and b == w]; print('gate', 'on ' if l else 'off', '| recogniser writes the TV down' if w else '| no words', '|', r)
if __name__ == "__main__": asyncio.run(main())
