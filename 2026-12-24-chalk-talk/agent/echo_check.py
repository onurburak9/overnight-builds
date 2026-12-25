"""How loud may the echo be before it stops the greeting? The agent's own voice comes back through the microphone 0.15 s later, at a set level, for 3 s.
Synthetic voice, a quiet room, LiveKit's own voice detector, aec_warmup_duration=None. No real room and no echo canceller. python agent/echo_check.py"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
import warmup_check as W
from test_hold import A, B
from livekit.agents import AgentSession
from fakes import RecordingLLM
from test_settle import Speaker
import time

VOICE = np.concatenate([A, B, A, B])[: 3 * 16000].astype(float); LOUD = VOICE[np.abs(VOICE) > 50]; DBFS = 20 * np.log10(np.sqrt(np.mean(LOUD ** 2)) / 32768)

async def one(db, **o):
    s = AgentSession(stt=W.Ear(), llm=RecordingLLM(), **o); log = []; heard = []
    s.on("agent_state_changed", lambda e: log.append((time.time(), e.new_state))); s.on("user_state_changed", lambda e: heard.append(e.new_state))
    x = W.Mic([(0.45, (VOICE * 10 ** (db / 20)).astype(np.int16))], 8) if db is not None else W.Mic([], 8)
    s.input.audio, s.output.audio = x, Speaker(); await s.start(W.Greeter(instructions="")); s.generate_reply(); await asyncio.sleep(6.5); await s.aclose()
    began = next(t for t, y in log if y == "speaking"); end = next((t for t, y in log if t > began and y != "speaking"), began + 6)
    return end - began, "speaking" in heard

async def main():
    sets = {"None": {"aec_warmup_duration": None}, "None, min_words=2": {"aec_warmup_duration": None, "turn_handling": {"interruption": {"min_words": 2}}}, "default (3 s)": {}}
    levels = [0, -10, -20, -30, -35, -40, -45, -50, -60, None]
    print(f"agent's voice at {DBFS:.0f} dBFS while it sounds; room noise {20 * np.log10(12 / 32768):.0f} dBFS; greeting 5 s\necho level    " + "".join(f"{k:>24}" for k in sets))
    for part in (levels[:5], levels[5:]):
        jobs = [(l, [asyncio.create_task(one(l, **o)) for o in sets.values()]) for l in part]
        for l, js in jobs:
            r = [await j for j in js]; print(f"{'no echo' if l is None else f'{l} dB':12}  " + "".join(f"{('stopped at %.1f s' % d if d < 4.8 else 'played whole') + ('' if v else ' (unheard)'):>24}" for d, v in r))

if __name__ == "__main__": asyncio.run(main())
