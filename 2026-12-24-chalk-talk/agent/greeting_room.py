"""The greeting in a real room: a client over WebRTC either talks over it or sends the agent's own voice back, quieter, as echo would (a closed loop:
when the agent goes quiet, so does the echo). Needs livekit-server --dev --bind 127.0.0.1. python agent/greeting_room.py"""
import asyncio, datetime, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from livekit import api, rtc
from livekit.agents import Agent, AgentSession
from fakes import RecordingLLM
from greeting import TalkOver, greet
from test_hold import A, B
from warmup_check import Ear

VOICE = np.concatenate([A, B, A, B, A, B])[: 5 * 16000]; VOICE = VOICE[: len(VOICE) // 320 * 320]; LEN = len(VOICE) / 16000
SETTINGS = {"default": {}, "None": dict(aec_warmup_duration=None), "greet()": dict(aec_warmup_duration=None, turn_handling={"interruption": {"discard_audio_if_uninterruptible": False}})}
URL, N = "ws://127.0.0.1:7880", 0

def token(room, who): return api.AccessToken("devkey", "secret").with_identity(who).with_ttl(datetime.timedelta(minutes=5)).with_grants(api.VideoGrants(room_join=True, room=room)).to_jwt()
async def sound():
    for i in range(0, len(VOICE), 320): yield rtc.AudioFrame(VOICE[i:i + 320].tobytes(), 16000, 1, 320)

async def one(kind, talk=None, echo=None, start=0.0, counter=None):
    global N
    N += 1; name = f"greet-{N}-{time.time():.0f}"; await asyncio.sleep(start); you, bot = rtc.Room(), rtc.Room(); out = rtc.AudioSource(16000, 1, queue_size_ms=40); ear = Ear(); states = []; back: asyncio.Queue = asyncio.Queue(); jobs = []; subscribed = asyncio.Event()
    def track(t, pub, who):
        async def listen():
            async for e in rtc.AudioStream(t, sample_rate=16000, num_channels=1): back.put_nowait(np.frombuffer(e.frame.data, np.int16).astype(float))
        if t.kind == rtc.TrackKind.KIND_AUDIO: jobs.append(asyncio.create_task(listen())); subscribed.set()
    you.on("track_subscribed", track); await you.connect(URL, token(name, "you")); await bot.connect(URL, token(name, "bot"))
    await you.local_participant.publish_track(rtc.LocalAudioTrack.create_audio_track("mic", out), rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
    s = AgentSession(stt=ear, llm=RecordingLLM(), **SETTINGS[kind]); s.on("agent_state_changed", lambda e: states.append((time.time(), e.new_state)))
    if counter: counter.attach(s)
    await s.start(Agent(instructions=""), room=bot); rng = np.random.default_rng(1); began = lambda: next((t for t, x in states if x == "speaking"), None)
    async def mic():
        buf = np.zeros(0); i = None
        while True:
            y = rng.normal(0, 12, 320)
            while not back.empty(): buf = np.concatenate([buf, back.get_nowait()])
            if echo is not None and len(buf) >= 320: y += buf[:320] * 10 ** (echo / 20)
            buf = buf[320:][-3200:]
            if talk is not None and began() and time.time() - began() >= talk: i = 0 if i is None else i + 320; y[: len(A[i:i + 320])] += A[i:i + 320]
            await out.capture_frame(rtc.AudioFrame(np.clip(y, -32768, 32767).astype(np.int16).tobytes(), 16000, 1, 320))
    m = asyncio.create_task(mic()); await asyncio.wait_for(subscribed.wait(), 10); await asyncio.sleep(1)
    if kind == "greet()": h = asyncio.create_task(greet(s, "hello", audio=sound()))
    else: h = asyncio.ensure_future(s.say("hello", audio=sound()).wait_for_playout())
    await asyncio.sleep(10.5); b = began(); spoke = [(x, t - b) for t, x in states if t >= b]; m.cancel(); [j.cancel() for j in jobs]; h.cancel(); await s.aclose(); await you.disconnect(); await bot.disconnect()
    loud = lambda a: sum(1 for i in range(0, len(a) - 160, 160) if np.sqrt(np.mean(a[i:i + 160].astype(float) ** 2)) > 200) * 0.01
    got = sum(d for _, r, d in ear.loud if r > 200); stops = [round(t, 1) for x, t in spoke if x != "speaking" and t < 9.8]; again = [round(t, 1) for x, t in spoke[1:] if x == "speaking"]
    return min(100, round(100 * got / loud(A))), stops, again

async def main():
    print(f"greeting of {LEN:.0f} s, real room; the caller speaks {len(A) / 16000:.1f} s")
    todo = [(k, dict(talk=0.8)) for k in SETTINGS] + [(k, dict(echo=e)) for e in (-20, -40) for k in SETTINGS] + [("None", dict(echo=e)) for e in (-45, -50, -60)]
    rs = []
    for i in range(0, len(todo), 3): rs += await asyncio.gather(*(one(k, start=0.3 * j, **o) for j, (k, o) in enumerate(todo[i:i + 3])))  # more at once and the audio falls behind
    for (k, o), (pct, stops, again) in zip(todo, rs):
        what = f"{pct}% of the voice reached the speech-to-text; " if "talk" in o else ""
        print(f"{'caller at 0.8 s' if 'talk' in o else 'echo %d dB' % o['echo']:16} {k:9} {what}agent went quiet at {stops}, spoke on at {again}")

async def count():
    for part in [dict(echo=-20), dict(echo=-40), dict(echo=-60)], [dict(talk=0.8), dict(talk=0.0), {}]:
        cs = [TalkOver() for _ in part]; await asyncio.gather(*(one("default", start=0.3 * j, counter=c, **o) for j, (o, c) in enumerate(zip(part, cs))))
        for o, c in zip(part, cs): print(f"{o or 'nobody speaks, no echo'}: {f'counted, heard {c.case.after} s into the greeting' if c.case else 'not counted'}")

if __name__ == "__main__": asyncio.run(count() if "count" in sys.argv else main())
