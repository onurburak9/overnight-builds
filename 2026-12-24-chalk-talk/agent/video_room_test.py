"""Do touch marks on a shared screen reach a model that watches it? A real room: a client shares a 15 fps screen where each touch
lights its own square for a moment, and a fake realtime model checks which squares it ever saw lit. Needs livekit-server --dev.
    python agent/video_room_test.py            (about 25 s: 3 set-ups x 6 calls x 4 touches)"""
import asyncio, json, random, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from livekit import rtc
from livekit.agents import Agent, AgentSession, llm, room_io
from room_test import URL, token
from sampler import TouchSampler
from test_realtime import FakeRealtime, FakeSession
W, H, N = 320, 180, 4

class Watcher(FakeSession):
    def __init__(self, m): super().__init__(m); self.lit = set(); self.frames = 0
    def push_video(self, frame):
        g = np.frombuffer(frame.convert(rtc.VideoBufferType.RGBA).data, np.uint8).reshape(frame.height, frame.width, 4)[..., 0]; self.frames += 1; w = frame.width // N
        self.lit |= {k for k in range(N) if g[:, k * w + 12:(k + 1) * w - 12].mean() > 128}
class Model(FakeRealtime):
    def session(self, **k): self.s = Watcher(self); return self.s

async def call(name, life, mk, seed):
    r = random.Random(seed); room = f"v-{time.time_ns()}-{seed}"; a, c = rtc.Room(), rtc.Room(); await a.connect(URL, token(room, "agent")); await c.connect(URL, token(room, "client"))
    src = rtc.VideoSource(W, H, is_screencast=True); await c.local_participant.publish_track(rtc.LocalVideoTrack.create_video_track("screen", src), rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_SCREENSHARE))
    m, sampler = Model(), mk(); s = AgentSession(llm=m, **({"video_sampler": sampler} if sampler else {})); await s.start(Agent(instructions=""), room=a, room_options=room_io.RoomOptions(video_input=True, audio_input=False, audio_output=False, text_output=False))
    if sampler: sampler.attach(a)
    base = time.time() + 5 + r.random() * 3; at = [base - 1.0, base + .3 + r.random() * .4, base + 1.4 + r.random() * .4, base + 2.4 + r.random() * .3]; sent = 0; said = False; end = base + 4
    while (now := time.time()) < end:
        if not said and now >= base: said = True; m.s.emit("input_speech_started", llm.InputSpeechStartedEvent())
        while sent < N and at[sent] <= now: await c.local_participant.publish_data(json.dumps({"id": str(sent), "seq": sent, "t": now}), reliable=True, topic="touch"); sent += 1
        px = np.zeros((H, W, 4), np.uint8); w = W // N
        for k in range(sent):
            if life is None or now < at[k] + life: px[:, k * w:(k + 1) * w] = 255
        src.capture_frame(rtc.VideoFrame(W, H, rtc.VideoBufferType.RGBA, px.tobytes())); await asyncio.sleep(1 / 15)
    out = len(m.s.lit), m.s.frames; await s.aclose(); await c.disconnect(); await a.disconnect(); return name, *out

async def main():
    R = []
    for name, life, mk in [("stock sampler, marks flash 0.6 s", .6, lambda: None), ("stock sampler, marks stay", None, lambda: None), ("TouchSampler, marks flash 0.6 s", .6, TouchSampler)]: R += await asyncio.gather(*(call(name, life, mk, i) for i in range(6)))
    for name in dict.fromkeys(r[0] for r in R): X = [r for r in R if r[0] == name]; print(f"{name:36} touches seen {sum(x[1] for x in X)} of {N * len(X)}, calls with all {sum(x[1] == N for x in X)} of {len(X)}, frames per call {sum(x[2] for x in X) / len(X):.1f}")
if __name__ == "__main__": asyncio.run(main())
