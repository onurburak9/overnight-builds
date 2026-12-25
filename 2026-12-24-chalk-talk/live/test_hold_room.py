"""live/run.py as you would run it (hold on), in a real room: a client sends speech over WebRTC, stops, touches, then says the rest.
Needs livekit-server --dev --bind 127.0.0.1. Only the words and the model are scripted."""
import asyncio, json, socket, sys, time
from pathlib import Path
import numpy as np, pytest
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "agent")]
import run as L
from fakes import RecordingLLM, ScriptedSTT, _Stream
from livekit import rtc
from livekit.agents import AgentSession, stt
from test_hold import A, B

class Ear(ScriptedSTT):
    """Writes down each half once the client says it has been spoken."""
    def __init__(self): super().__init__([]); self.q = asyncio.Queue()
    def stream(self, **k): s = super().stream(**k); s.__class__ = _Ear; return s
class _Ear(_Stream):
    async def _run(self):
        while True:
            text = await self._stt.q.get(); self._event_ch.send_nowait(stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language="en", text=text, confidence=1.0)]))

async def go(hold, half="five sets a screen for him", *more, finger=0.4):
    a = L.args(["--hold", str(hold), *more]); a.url, a.key, a.secret = "ws://127.0.0.1:7880", "devkey", "secret"; name = f"hold-{hold}{len(half)}-{time.time():.0f}"; ear, model = Ear(), RecordingLLM(0.1); ready = asyncio.Event()
    task = asyncio.create_task(L.join(name, a, lambda a: AgentSession(stt=ear, llm=model))); me = rtc.Room()
    me.on("data_received", lambda p: ready.set() if p.topic == "coach" else None); await me.connect(a.url, L.token(a, name, "you"))
    src = rtc.AudioSource(16000, 1, queue_size_ms=40);  # the default sends up to a second ahead, and the touch would land too early
    await me.local_participant.publish_track(rtc.LocalAudioTrack.create_audio_track("mic", src), rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)); await asyncio.wait_for(ready.wait(), 15)
    async def say(x):
        for i in range(0, len(x), 320): y = np.pad(x[i:i + 320], (0, max(0, 320 - len(x[i:i + 320])))); await src.capture_frame(rtc.AudioFrame(y.astype(np.int16).tobytes(), 16000, 1, 320))
    quiet = lambda s: say(np.random.default_rng(1).normal(0, 12, int(s * 16000)))
    async def touch(): await me.local_participant.publish_data(json.dumps({"id": "t1", "seq": 1, "t": 1, "x": 25, "y": 8, "near": None}), reliable=True, topic="touch")
    await quiet(1); await say(A); ear.q.put_nowait(half); await quiet(finger); await touch(); await quiet(1.8 - finger); await say(B); ear.q.put_nowait("right here"); await quiet(2)
    await me.disconnect(); await asyncio.wait_for(task, 15); return [x for _, x in model.asked]

@pytest.mark.parametrize("hold,first", [(2, "five sets a screen for him right here\n[touches in order: #1 touch (25,8)]"), (0, "five sets a screen for him")])
def test_a_pause_to_point_in_a_real_room(hold, first):
    try: socket.create_connection(("127.0.0.1", 7880), 1).close()
    except OSError: pytest.skip("no local LiveKit server")
    asked = asyncio.run(go(hold)); assert asked[0 if hold == 0 else -1].startswith(first), asked
    assert hold == 0 or all("right here" in x or x == asked[0] for x in asked), asked; print(asked)

@pytest.mark.parametrize("half,whole", [("he goes to", True), ("he screens", False)])
def test_the_cheaper_setting_in_a_real_room(half, whole):
    try: socket.create_connection(("127.0.0.1", 7880), 1).close()
    except OSError: pytest.skip("no local LiveKit server")
    asked = asyncio.run(go(2, half, "--quick", "0.3", finger=0.7)); print(asked)
    # asked[0] may be LiveKit's early reply, thrown away when the sentence goes on
    assert asked[-1].startswith(f"{half} right here\n[touches in order: #1" if whole else "right here"), asked
