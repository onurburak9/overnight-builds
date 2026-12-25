"""The whole live page end to end, with a scripted ear and a fake model: headless Chrome, a local LiveKit server, real packets.
Needs livekit-server --dev --bind 127.0.0.1, and a folder with puppeteer@23 and livekit-client@2 (PUP, default /tmp/pup)."""
import asyncio, json, os, re, socket, sys
from pathlib import Path
import pytest
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "agent")]
import fakes
import run as L
from aiohttp import web
from fakes import RecordingLLM, ScriptedSTT, _Reply
from livekit.agents import AgentSession, llm
PUP = Path(os.environ.get("PUP", "/tmp/pup")); CLIENT = PUP / "node_modules/livekit-client/dist/livekit-client.esm.mjs"

def test_steps_the_board_cannot_draw_are_sent_back():
    S = L.Step
    good, bad = L.board([S(act="move", who="O2", x=60, y=5), S(act="pass", who="O1", to_player="O1"), S(act="move", who="O7", x=1, y=1), S(act="dribble", who="O1"), S(act="screen", who="O5", for_player="O1", same_time_as_previous=True)])
    assert good == [{"act": "move", "who": "O2", "to": [50, 5]}, {"act": "screen", "who": "O5", "for": "O1", "with_prev": True}] and len(bad) == 3

class Drawer(RecordingLLM):
    """Moves the first touched player to each later spot, so what it draws can only come from the touches."""
    def chat(self, **k): r = super().chat(**k); r.__class__ = _Draw; return r
class _Draw(_Reply):
    async def _run(self):
        if self._chat_ctx.items[-1].type == "function_call_output": d = llm.ChoiceDelta(role="assistant", content="Got it.")
        else:
            t = self._llm.asked[-1][1]; who = re.search(r"near (O\d)", t).group(1); spots = [(int(x), int(y)) for x, y in re.findall(r"\((\d+),(\d+)\)", t)][1:]
            d = llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name="draw_play", call_id=f"c{self.n}", arguments=json.dumps({"steps": [{"act": "move", "who": who, "x": x, "y": y} for x, y in spots]}))])
        self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=d))

class Ear(ScriptedSTT):
    """Hears the sentence once two touches have arrived, however slow the page was."""
    def stream(self, **k): st = super().stream(**k); st.__class__ = _Ear; return st
class _Ear(fakes._Stream):
    async def _run(self):
        coaches, self._stt.script = self._stt.script, [(0.1, "start", ""), (0.5, "final", "he goes there"), (0.6, "end", "")]
        while not (coaches and coaches[0].touches.version >= 2): await asyncio.sleep(0.05)
        await super()._run()

JS = r"""
const p=require('puppeteer');let G;(async()=>{const b=await p.launch({args:['--no-sandbox','--no-proxy-server','--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--disable-features=WebRtcHideLocalIpsWithMdns']}),g=await b.newPage(),errs=[];G=()=>g.evaluate(()=>document.body.innerText.slice(-400)).then(t=>t+' '+errs);g.on('pageerror',e=>errs.push(e.message));
await g.goto(process.argv[2]);await g.click('#start');await g.waitForFunction(()=>document.getElementById('state').textContent==='Listening.',{timeout:15000});
const tap=async(x,y)=>{const q=await g.evaluate((x,y)=>{const q=new DOMPoint(x,47-y).matrixTransform(document.getElementById('court').getScreenCTM());return[q.x,q.y]},x,y);await g.mouse.click(...q)},steps=()=>g.$$eval('#steps li',l=>l.map(x=>x.textContent));
await tap(33,17);await tap(25,8);await g.waitForFunction(()=>document.querySelectorAll('#steps li').length===1,{timeout:15000});const spoken=await steps();await new Promise(r=>setTimeout(r,2500));
await tap(25,8);await tap(3,3);await tap(47,3);await g.type('#text','he goes there then there');await g.keyboard.press('Enter');await g.waitForFunction(()=>document.querySelectorAll('#steps li').length===2,{timeout:15000});await new Promise(r=>setTimeout(r,500));
console.log(JSON.stringify({spoken,typed:await steps(),log:await g.$$eval('#log li',l=>l.map(x=>x.className+': '+x.textContent)),errs}));await g.screenshot({path:'live.png'});await g.waitForFunction(()=>document.getElementById('state').textContent==='The session ended.',{timeout:20000});console.log('ended');await b.close()})().catch(async e=>{console.error(e.message,'| page:',await G?.());process.exit(1)});
"""

@pytest.mark.skipif(not CLIENT.exists(), reason="no livekit-client")
def test_touch_talk_type_on_the_live_page(monkeypatch):
    try: socket.create_connection(("127.0.0.1", 7880), 1).close()
    except OSError: pytest.skip("no local LiveKit server")
    for k, v in dict(LIVEKIT_URL="ws://127.0.0.1:7880", LIVEKIT_API_KEY="devkey", LIVEKIT_API_SECRET="secret").items(): monkeypatch.setenv(k, v)
    model = Drawer(0.1); coaches = []; init = L.Coach.__init__
    monkeypatch.setattr(L.Coach, "__init__", lambda self, *x, **k: (init(self, *x, **k), coaches.append(self))[0])
    async def go():
        a = L.args(["--hold", "0", "--port", "8091", "--minutes", "0.2", "--client", str(CLIENT)]); run = web.AppRunner(L.app(a, lambda a: AgentSession(stt=Ear(coaches), llm=model, turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.3, "max_delay": 0.5}}))); await run.setup(); await web.TCPSite(run, "127.0.0.1", a.port).start()
        import aiohttp
        async with aiohttp.ClientSession() as s, s.post("http://127.0.0.1:8091/start", headers={"Origin": "http://evil.example"}) as r: assert r.status == 403
        (PUP / "live_test.cjs").write_text(JS); pr = await asyncio.create_subprocess_exec("node", "live_test.cjs", "http://localhost:8091/", cwd=PUP, stdout=-1, stderr=-1); out, err = await asyncio.wait_for(pr.communicate(), 55); await run.cleanup(); return out.decode(), err.decode()
    out, err = asyncio.run(go()); assert out, err
    r = json.loads(out.splitlines()[0]); assert r["errs"] == [], r; assert out.splitlines()[-1] == "ended"  # time up: the browser is sent away too
    assert r["spoken"] == ["5 cuts to the rim"], (r, model.asked)
    assert r["typed"] == ["5 cuts to the left corner", "5 cuts to the right corner"], (r, model.asked)  # O5 was found where the first play left them
    assert any(x == "you: he goes there" for x in r["log"]) and any(x.startswith("coach: Got it") for x in r["log"]), r["log"]

def test_a_coach_nobody_joins_and_a_broken_model_both_end(monkeypatch, caplog):
    try: socket.create_connection(("127.0.0.1", 7880), 1).close()
    except OSError: pytest.skip("no local LiveKit server")
    for k, v in dict(LIVEKIT_URL="ws://127.0.0.1:7880", LIVEKIT_API_KEY="devkey", LIVEKIT_API_SECRET="secret").items(): monkeypatch.setenv(k, v)
    from livekit import rtc
    class Broken(RecordingLLM):
        def chat(self, **k): r = super().chat(**k); r.__class__ = _Boom; return r
    class _Boom(_Reply):
        async def _run(self): raise RuntimeError("402")
    async def broken():
        a = L.args([]); me = rtc.Room(); got = []; me.on("data_received", lambda p: got.append(json.loads(p.data)) if p.topic == "coach" else None); gone = asyncio.Event(); me.on("disconnected", lambda *x: gone.set())
        await me.connect(a.url, L.token(a, "broken", "you")); t = asyncio.create_task(L.join("broken", a, lambda a: AgentSession(llm=Broken(0.01))))
        while {"ready": True} not in got: await asyncio.sleep(0.05)
        for _ in range(6):
            if gone.is_set(): break
            await me.local_participant.send_text("he goes there", topic="lk.chat"); await asyncio.sleep(0.8)
        await asyncio.wait_for(t, 15); await asyncio.wait_for(gone.wait(), 5); return got
    async def alone():
        import time; t0 = time.time(); real = asyncio.wait_for; monkeypatch.setattr(L.asyncio, "wait_for", lambda f, s: real(f, 1 if s == 20 else s)); await L.join("alone", L.args([]), lambda a: AgentSession(llm=RecordingLLM())); return time.time() - t0
    got = asyncio.run(broken()); assert any("problem" in g for g in got), got
    assert asyncio.run(alone()) < 8

RELOAD = r"""
const p=require('puppeteer');(async()=>{const b=await p.launch({args:['--no-sandbox','--no-proxy-server','--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--disable-features=WebRtcHideLocalIpsWithMdns']}),g=await b.newPage();
const up=async()=>{await g.click('#start');await g.waitForFunction(()=>document.getElementById('state').textContent==='Listening.',{timeout:15000})};await g.goto(process.argv[2]);await up();await g.reload();await up();console.log('twice');await g.close();await new Promise(r=>setTimeout(r,300));await b.close()})().catch(e=>{console.error(e.message);process.exit(1)});
"""

@pytest.mark.skipif(not CLIENT.exists(), reason="no livekit-client")
def test_reload_and_closing_the_tab_end_the_session(monkeypatch):
    try: socket.create_connection(("127.0.0.1", 7880), 1).close()
    except OSError: pytest.skip("no local LiveKit server")
    for k, v in dict(LIVEKIT_URL="ws://127.0.0.1:7880", LIVEKIT_API_KEY="devkey", LIVEKIT_API_SECRET="secret").items(): monkeypatch.setenv(k, v)
    ended, join = [], L.join
    async def watched(*x): await join(*x); ended.append(x[0])
    monkeypatch.setattr(L, "join", watched)
    async def go():
        a = L.args(["--hold", "0", "--port", "8092", "--client", str(CLIENT)]); run = web.AppRunner(L.app(a, lambda a: AgentSession(stt=ScriptedSTT([]), llm=RecordingLLM()))); await run.setup(); await web.TCPSite(run, "127.0.0.1", a.port).start()
        (PUP / "reload_test.cjs").write_text(RELOAD); pr = await asyncio.create_subprocess_exec("node", "reload_test.cjs", "http://localhost:8092/", cwd=PUP, stdout=-1, stderr=-1); out, err = await asyncio.wait_for(pr.communicate(), 50)
        for _ in range(250):
            if len(ended) == 2: break
            await asyncio.sleep(0.1)
        n = len(ended); await run.cleanup(); return out.decode(), err.decode(), n
    out, err, n = asyncio.run(go()); assert "twice" in out, err; assert n == 2, "a coach stayed behind"
