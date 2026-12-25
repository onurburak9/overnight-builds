"""Talk to the board for real: a small web page, your microphone, LiveKit and a real model, all from one command.

    pip install "livekit-agents==1.9.7" livekit-api aiohttp
    export LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=...
    python live/run.py                       # then open http://localhost:8090 in Chrome, press Start, touch and talk
    python live/run.py --llm google/gemini-2.5-flash --stt deepgram/nova-3

Speech and model run through LiveKit Inference on your keys, so a session costs money while it is open. Only for your own
machine: the server listens on 127.0.0.1 and hands a room token to whoever asks.
"""
from __future__ import annotations

import argparse, asyncio, json, logging, os, sys, time, uuid
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
from aiohttp import web
from livekit import api, rtc
from livekit.agents import AgentSession, function_tool, room_io, utils
from pydantic import BaseModel
from cutins import CutIns
from hold import patient
from touches import TouchAgent, TouchLog

log = logging.getLogger("live")
PLAYERS = {f"{t}{i}" for t in "OX" for i in range(1, 6)}
WORDS = """You turn what a basketball fan or coach says while touching a play board into a drawn play.
Court in feet: x 0-50 left to right, y 0 at the baseline up to 47, hoop at (25,5). Offense O1-O5 ("one".."five"), defense X1-X5 ("x two").
Named places: rim (25,6), corners (3,3) (47,3), wings (7,24) (43,24), elbows (17,19) (33,19), blocks (18,7) (32,7), top of the key (25,30).
At the start O1 (25,30) has the ball; O2 (7,24), O3 (43,24), O4 (17,17), O5 (33,17).
The touches are listed after the words, in the order they were made, with the player who stands near by now. People often touch up to a second BEFORE the word, sometimes after it. A touch may be a stray. "he" often has no touch and refers back.
On a self-correction keep only the corrected version. The ball holder's movement is "dribble"; everyone else's is "move".
Each time something changes, call draw_play with the WHOLE play so far, then say at most five words. If a "he", "here" or "there" can't be settled, ask one short question instead."""


class Step(BaseModel):
    act: Literal["move", "dribble", "pass", "handoff", "screen", "shoot", "mark"]
    who: str
    """O1 to O5 or X1 to X5"""
    x: float | None = None
    y: float | None = None
    to_player: str | None = None
    """for pass and handoff"""
    for_player: str | None = None
    """for screen: who it helps"""
    same_time_as_previous: bool = False


def board(steps: list[Step]) -> tuple[list[dict], list[str]]:
    """The model's steps as the page draws them, and what is wrong with the ones it can't."""
    out, bad = [], []
    for n, s in enumerate(steps[:20], 1):
        spot = [min(50, max(0, s.x)), min(47, max(0, s.y))] if s.x is not None and s.y is not None else None
        if s.who not in PLAYERS:
            bad.append(f"step {n}: no player {s.who!r}"); continue
        o: dict = {"act": s.act, "who": s.who}
        if s.act in ("pass", "handoff"):
            if s.to_player not in PLAYERS or s.to_player == s.who:
                bad.append(f"step {n}: a {s.act} needs another player in to_player"); continue
            o["to"] = s.to_player
        elif spot:
            o["to"] = spot
        elif s.act in ("move", "dribble"):
            bad.append(f"step {n}: a {s.act} needs x and y"); continue
        if s.for_player in PLAYERS and s.for_player != s.who:
            o["for"] = s.for_player
        if s.same_time_as_previous and out:
            o["with_prev"] = True
        out.append(o)
    return out, bad


class Coach(TouchAgent):
    redo_tools = True  # drawing the play again does no harm

    def __init__(self, room: rtc.Room, hold: float = 0, quick: float | None = None) -> None:
        touches = TouchLog(lambda d: f"touch ({float(d['x']):.0f},{float(d['y']):.0f})" + (f" near {d['near']}" if d.get("near") in PLAYERS else ""), max_age=300)
        # a touch in a silence keeps the turn open: people stop talking to point
        turns = patient(touches, hold=hold, quick=quick) if hold else None
        super().__init__(instructions=WORDS, touches=touches, **({"turn_handling": turns} if turns else {}))
        self.hold = turns and turns["turn_detection"]
        self.room = room
        touches.attach(room)

    @function_tool
    async def draw_play(self, steps: list[Step]) -> str:
        """Draw the whole play on the board and run it. Replaces what was there."""
        good, bad = board(steps)
        await self.room.local_participant.publish_data(json.dumps({"steps": good}), reliable=True, topic="play")
        return "Drawn." if not bad else "Drawn without these, fix them and draw again: " + "; ".join(bad)


def real_session(a) -> AgentSession:
    return AgentSession(stt=a.stt, llm=a.llm, tts=a.tts or None)


async def join(name: str, a, make) -> None:
    room, session, coach = rtc.Room(), None, None

    async def tell(**what) -> None:
        if room.isconnected():
            await room.local_participant.publish_data(json.dumps(what), reliable=True, topic="coach")

    try:
        async with utils.http_context.open():
            await room.connect(a.url, token(a, name, "coach"))
            session, gone, came = make(a), asyncio.Event(), asyncio.Event()
            room.on("participant_connected", lambda p: came.set()); room.on("participant_disconnected", lambda p: gone.set()); room.on("disconnected", lambda *x: gone.set())
            session.on("close", lambda e: gone.set())  # LiveKit closes the session itself after repeated errors
            session.on("error", lambda e: asyncio.ensure_future(tell(problem=type(getattr(e.error, "error", e.error)).__name__)))
            if room.remote_participants:
                came.set()
            try:
                await asyncio.wait_for(came.wait(), 20)  # a tab closed while connecting never comes
                coach = Coach(room, a.hold, a.quick)
                CutIns(on_case=lambda c: log.warning("the coach may have cut you off after %r (%.1f s of silence, touch in it: %s)", c.first_half, c.gap, c.touched)).attach(session, touches=coach.touches)
                text_in = room_io.TextInputOptions(text_input_cb=coach.text_input)
                await session.start(coach, room=room, room_options=room_io.RoomOptions(audio_output=bool(a.tts), text_input=text_in))
                await tell(ready=True)
                await asyncio.wait_for(gone.wait(), a.minutes * 60)  # an open tab must not run up a bill
            except asyncio.TimeoutError:
                log.info("closing %s: nobody came, or its time was up", name)
    except Exception:
        log.exception("the session stopped")
    finally:
        if coach and coach.hold:
            coach.hold.release()
        if session:
            await session.aclose()
        await room.disconnect()
        try:  # also sends the browser away, so its microphone goes off
            async with api.LiveKitAPI(a.url, a.key, a.secret) as lk:
                await lk.room.delete_room(api.DeleteRoomRequest(room=name))
        except Exception as e:
            log.info("could not delete %s (it closes by itself once empty): %s", name, e)


def token(a, room: str, who: str) -> str:
    return api.AccessToken(a.key, a.secret).with_identity(who).with_grants(api.VideoGrants(room_join=True, room=room)).to_jwt()


def app(a, make=real_session) -> web.Application:
    w, tasks = web.Application(), set()

    async def start(req: web.Request) -> web.Response:
        # another site open in the same browser must not be able to start paid sessions
        if req.headers.get("Origin") not in (f"http://localhost:{a.port}", f"http://127.0.0.1:{a.port}"):
            raise web.HTTPForbidden()
        name = f"board-{uuid.uuid4().hex[:10]}"
        t = asyncio.create_task(join(name, a, make)); tasks.add(t); t.add_done_callback(tasks.discard)
        return web.json_response({"url": a.url, "token": token(a, name, "you")})

    async def client(_):
        return web.FileResponse(a.client, headers={"Content-Type": "text/javascript"})

    async def page(req):
        return web.FileResponse(ROOT / "live/index.html")

    async def stop(_):
        for t in list(tasks):
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    w.router.add_get("/", page); w.router.add_post("/start", start); w.router.add_static("/lib", ROOT / "lib")
    if a.client:
        w.router.add_get("/livekit-client.mjs", client)
    w.on_shutdown.append(stop)
    return w


def args(argv=None):
    p = argparse.ArgumentParser(); p.add_argument("--llm", default="openai/gpt-4.1-mini"); p.add_argument("--stt", default="deepgram/nova-3"); p.add_argument("--tts", default="", help="empty: the coach answers in text on the page")
    p.add_argument("--port", type=int, default=8090); p.add_argument("--hold", type=float, default=2.0, help="seconds a touch keeps your turn open while you are silent, 0 for LiveKit's own timing"); p.add_argument("--quick", type=float, help="answer whole-sounding sentences after this many seconds, such as 0.3, and wait 0.8 only after words like \"to\""); p.add_argument("--minutes", type=float, default=10); p.add_argument("--client", help="a local livekit-client.esm.mjs instead of the one from jsDelivr")
    a = p.parse_args(argv); a.url, a.key, a.secret = (os.environ.get(k, "") for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"))
    return a


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO); a = args()
    if not (a.url and a.key and a.secret):
        sys.exit("Set LIVEKIT_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET first.")
    web.run_app(app(a), host="127.0.0.1", port=a.port)
