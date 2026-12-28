"""Talking over the read-back, with a voice and a loudspeaker that take real time (silence, about 60 ms a letter)."""
import asyncio, time
from livekit import rtc
from livekit.agents import Agent, AgentSession, tts
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from livekit.agents.voice import io
from sayback.livekit_task import SayItBackTask
from tests.test_livekit import Ear, Silence
PACE = 0.06

class Mouth(tts.TTS):
    def __init__(self): super().__init__(capabilities=tts.TTSCapabilities(streaming=False), sample_rate=16000, num_channels=1)
    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS): return _Say(tts=self, input_text=text, conn_options=conn_options)
class _Say(tts.ChunkedStream):
    async def _run(self, out):
        out.initialize(request_id="x", sample_rate=16000, num_channels=1, mime_type="audio/pcm")
        out.push(bytes(2 * int(16000 * PACE * len(self.input_text)))); out.flush()

class Speaker(io.AudioOutput):
    """Plays in real time and, like a LiveKit room, reports how much of the line was heard when it is cut off."""
    def __init__(self): super().__init__(label="speaker", capabilities=io.AudioOutputCapabilities(pause=False), sample_rate=16000); self.t0 = None; self.dur = 0.0; self.line = ""; self.task = None
    async def capture_frame(self, f):
        await super().capture_frame(f)
        if self.t0 is None: self.t0 = time.time(); self.dur = 0.0; self.on_playback_started(created_at=self.t0)
        self.dur += f.duration
    def flush(self):
        super().flush()
        if self.t0 is not None and not self.task: self.task = asyncio.create_task(self._end(self.t0 + self.dur - time.time()))
    async def _end(self, s): await asyncio.sleep(max(0, s)); self._done(False)
    def _done(self, cut):
        p = min(self.dur, time.time() - self.t0); self.t0 = None; self.task = None
        self.on_playback_finished(playback_position=p, interrupted=cut, synchronized_transcript=self.line[:int(p / PACE)] if cut else self.line)
    def clear_buffer(self):
        if self.t0 is None: return
        if self.task: self.task.cancel()
        self._done(True)

def call(script, **kw):
    """script: [(seconds after the agent's line starts, what the caller says)]"""
    async def main():
        ear, sp, said = Ear(), Speaker(), []; out = asyncio.get_running_loop().create_future(); starts = asyncio.Queue()
        class Task(SayItBackTask): pass
        class Host(Agent):
            async def on_enter(self):
                say = s.say
                def spy(text, **k): said.append(text); sp.line = text; return say(text, **k)
                s.say = spy; out.set_result(await Task(**kw))
        s = AgentSession(stt=ear, tts=Mouth(), turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.1, "max_delay": 0.3}, "interruption": {"min_duration": 0.0}})
        sp.on("playback_started", lambda e: starts.put_nowait(1)); s.input.audio = Silence(); s.output.audio = sp; await s.start(Host(instructions=""))
        async def talk():
            for wait, text in script: await starts.get(); await asyncio.sleep(wait); ear.hears(text)
        t = asyncio.create_task(talk())
        try: r = await asyncio.wait_for(out, 15)
        finally: t.cancel(); await s.aclose()
        return r, said
    return asyncio.run(main())

def test_a_yes_before_the_end_does_not_confirm():
    r, said = call([(2.6, "P A B 4 7"), (0.7, "yeah"), (3.6, "yes")], policy="readback"); assert (r.value, r.status) == ("PAB47", "confirmed"), said
    assert said[2].startswith("Let me finish. I have"), said
def test_a_yes_over_the_closing_question_counts():
    r, said = call([(2.6, "P A B"), (1.35, "yes")], policy="readback"); assert r.status == "confirmed" and len(said) == 2, said
def test_a_correction_may_interrupt():
    r, said = call([(2.6, "T A B 4 7"), (0.7, "no, P as in Peter"), (3.6, "yes")], policy="readback"); assert (r.value, r.status) == ("PAB47", "confirmed"), said
