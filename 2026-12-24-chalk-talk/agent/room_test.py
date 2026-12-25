"""Touches over a real LiveKit room: a client publishes data packets while a scripted ear hears the sentence.
Start a local server first: livekit-server --dev. Then: python agent/room_test.py  (about 15 s, prints one line per case)"""
import asyncio, json, logging, statistics as st, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from livekit import api, rtc
from livekit.agents import AgentSession, room_io
from fakes import RecordingLLM, ScriptedSTT, Silence
from touches import TOPIC, TouchAgent
logging.getLogger("livekit").setLevel(logging.CRITICAL)
URL, KEY, SECRET = "ws://127.0.0.1:7880", "devkey", "secret"

def token(room, who): return api.AccessToken(KEY, SECRET).with_identity(who).with_grants(api.VideoGrants(room_join=True, room=room)).to_jwt()

async def case(name, sends, script, reliable=True, secs=3.2):
    room = f"touch-{time.time_ns()}"; a, c = rtc.Room(), rtc.Room()
    await a.connect(URL, token(room, "agent")); await c.connect(URL, token(room, "client")); await asyncio.sleep(0.3)
    model = RecordingLLM(); s = AgentSession(stt=ScriptedSTT(script), llm=model, turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.4, "max_delay": 0.6}})
    agent = TouchAgent(instructions=""); agent.touches.attach(a); lag = []; a.on("data_received", lambda p: p.topic == TOPIC and lag.append(1000 * (time.time() - json.loads(p.data)["t"])))
    s.input.audio = Silence(); await s.start(agent); t0 = time.time()
    for n, (at, text) in enumerate(sends, 1):
        await asyncio.sleep(max(0, t0 + at - time.time())); await c.local_participant.publish_data(json.dumps({"id": f"c{n}", "seq": n, "t": time.time(), "text": text}), reliable=reliable, topic=TOPIC)
    await asyncio.sleep(max(0, t0 + secs - time.time())); used = model.asked[-1][1].split("\n")[-1] if model.asked else None
    await s.aclose(); await c.disconnect(); await a.disconnect()
    want = "[touches in order: " + "; ".join(f"#{i} {t}" for i, (_, t) in enumerate(sends, 1)) + "]"
    return name, used == want, len(model.asked), len(lag), round(st.median(lag), 1) if lag else None, round(max(lag), 1) if lag else None, used if used != want else ""

ONE = [(0.2, "start", ""), (0.5, "interim", "he goes"), (0.95, "preflight", "he goes there"), (1.2, "final", "he goes there"), (1.25, "end", "")]
async def main():
    burst = [(0.3 + 0.01 * i, f"({i},5)") for i in range(30)]
    R = await asyncio.gather(case("two touches", [(0.1, "O5"), (0.8, "(25,8)")], ONE), case("last touch after the early reply began", [(0.1, "O5"), (1.4, "(25,8)")], ONE), case("30 touches in 0.3 s", burst, ONE), case("30 touches in 0.3 s, lossy channel", burst, ONE, reliable=False))
    for r in R: print(f"{r[0]:40} right {r[1]}  model asked {r[2]}x  packets {r[3]}  delay median {r[4]} ms, worst {r[5]} ms {r[6]}")
    return all(r[1] for r in R)
if __name__ == "__main__": sys.exit(0 if asyncio.run(main()) else 1)
