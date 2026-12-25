"""What does the speech-to-text get while the agent speaks its first words? The user says "five sets a screen for him" over a 5 s greeting.
Runs LiveKit's own voice detector on real audio frames; prints how much of the user's voice reached the speech-to-text. The
scripted ear hears no words, so the last rows show a sound like echo or a cough: with min_words it no longer stops the greeting (but a lone "yes" then gets no reply: README). python agent/warmup_check.py"""
import asyncio, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from livekit.agents import AgentSession
from fakes import RecordingLLM, ScriptedSTT, _Stream
from test_hold import A, Mic
from test_settle import Speaker, Talker

class EarStream(_Stream):
    async def _run(self):
        async for f in self._input_ch:
            if hasattr(f, "data"): self._stt.loud.append((time.time(), float(np.sqrt(np.mean(np.frombuffer(f.data, np.int16).astype(float) ** 2))), f.duration))

class Ear(ScriptedSTT):
    def __init__(self): super().__init__([]); self.loud = []
    def stream(self, **k): r = super().stream(); r.__class__ = EarStream; return r

class Greeter(Talker):
    async def tts_node(self, text, settings):
        from livekit import rtc
        async for _ in text: pass
        for _ in range(50): yield rtc.AudioFrame(bytes(3200), 16000, 1, 1600)

async def one(at, **opts):
    ear = Ear(); s = AgentSession(stt=ear, llm=RecordingLLM(), **opts); states = []
    s.on("agent_state_changed", lambda e: states.append((time.time(), e.new_state)))
    s.input.audio, s.output.audio = Mic([(at, A)], 8), Speaker(); await s.start(Greeter(instructions="")); t0 = time.time(); s.generate_reply(); await asyncio.sleep(7); await s.aclose()
    began = next(t for t, x in states if x == "speaking") - t0; stopped = next((t - t0 for t, x in states if x == "listening" and t - t0 > began), 7)
    said = sum(1 for i in range(0, len(A) - 320, 320) if np.sqrt(np.mean(A[i:i + 320].astype(float) ** 2)) > 200) * 0.02
    return round(began, 1), round(stopped, 1), round(100 * min(1, sum(d for _, r, d in ear.loud if r > 200) / said))

async def main():
    jobs = [(name, at, asyncio.create_task(one(at, **o))) for name, o in (("default", {}), ("aec_warmup_duration=None", {"aec_warmup_duration": None}),
             ("None and min_words=2", {"aec_warmup_duration": None, "turn_handling": {"interruption": {"min_words": 2}}})) for at in (0.8, 1.6, 3.4)]
    print(f"greeting of 5 s, user speaks for {len(A) / 16000:.1f} s")
    for name, at, j in jobs: b, e, pct = await j; print(f"{name:26} user starts at {at} s: {pct:3d}% of the voice reached the speech-to-text; agent spoke from {b} to {e} s")

if __name__ == "__main__": asyncio.run(main())
