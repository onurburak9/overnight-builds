"""cutins.py inside a whole LiveKit worker: a real job in its own process, then the worker's /metrics.
Needs livekit-server --dev --bind 127.0.0.1. python agent/worker_test.py"""
import asyncio, os, sys, tempfile, time, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from livekit import api, rtc
from livekit.agents import AgentServer, JobContext

async def entry(ctx: JobContext):
    from cutins import CutIns
    import test_hold
    await ctx.connect()
    print("job process", os.getpid(), await test_hold.call(False, 1.6, [0.4], 5.0, delay=0.3, watch=CutIns()), flush=True)

async def main():
    os.environ |= {"LIVEKIT_URL": "ws://127.0.0.1:7880", "LIVEKIT_API_KEY": "devkey", "LIVEKIT_API_SECRET": "secret"}
    d = tempfile.mkdtemp(); port = 8099
    w = AgentServer(prometheus_port=port, prometheus_multiproc_dir=d, host="127.0.0.1", port=8098, num_idle_processes=1); w.rtc_session(entry)
    t = asyncio.create_task(w.run(devmode=True)); print("worker process", os.getpid()); await asyncio.sleep(4)
    room = rtc.Room(); tok = api.AccessToken("devkey", "secret").with_identity("me").with_grants(api.VideoGrants(room_join=True, room=f"m{int(time.time())}")).to_jwt()
    await room.connect("ws://127.0.0.1:7880", tok); got = ""
    for _ in range(25):
        await asyncio.sleep(1); got = (await asyncio.to_thread(lambda: urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/metrics").read())).decode()
        if 'voice_cut_ins_total{' in got: break
    await asyncio.sleep(3); print("\n".join(l for l in got.splitlines() if l.startswith(("voice_user_turns_total", "voice_cut_ins_total", "voice_cut_in_gap_seconds_count"))) or "NOTHING in /metrics")
    await room.disconnect(); await w.aclose(); t.cancel()

if __name__ == "__main__": asyncio.run(main())
