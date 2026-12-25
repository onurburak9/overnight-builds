"""A real browser (livekit-client in headless Chrome) sends touches to TouchLog through a local LiveKit server.
livekit-server --dev running, and /tmp/pup with puppeteer@23 and livekit-client installed. python scripts/browser_touch.py"""
import asyncio, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "agent"))
from livekit import rtc
from room_test import URL, token
from touches import TouchLog
JS = r"""
const p=require('puppeteer'),fs=require('fs');(async()=>{const b=await p.launch({args:['--no-sandbox','--no-proxy-server','--disable-features=WebRtcHideLocalIpsWithMdns']});const g=await b.newPage();await g.setContent('<div id=board style="width:300px;height:300px"></div>');await g.addScriptTag({content:fs.readFileSync('/tmp/pup/lk.js','utf8')});
await g.evaluate(async(url,tok)=>{window.room=new LivekitClient.Room();await room.connect(url,tok);let seq=0;board.addEventListener('pointerdown',e=>{const t={id:crypto.randomUUID?.()??String(Math.random()),seq:++seq,t:performance.timeOrigin/1000+performance.now()/1000,x:e.offsetX/6,y:e.offsetY/6};room.localParticipant.publishData(new TextEncoder().encode(JSON.stringify(t)),{reliable:true,topic:'touch'})})},process.argv[2],process.argv[3]);
const r=await(await g.$('#board')).boundingBox();for(const [x,y] of [[60,60],[150,30],[240,120]]){await g.mouse.click(r.x+x,r.y+y);await new Promise(r=>setTimeout(r,150))}await new Promise(r=>setTimeout(r,400));await b.close()})().catch(e=>{console.error(e.message);process.exit(1)});
"""
async def main():
    name = f"b-{time.time_ns()}"; room = rtc.Room(); await room.connect(URL, token(name, "agent"))
    log = TouchLog(lambda d: f"({d['x']:.0f},{d['y']:.0f})"); lag = []; room.on("data_received", lambda p: lag.append(round(1000 * (time.time() - json.loads(p.data)["t"]), 1))); log.attach(room)
    open("/tmp/pup/bt.cjs", "w").write(JS); pr = await asyncio.create_subprocess_exec("node", "bt.cjs", URL, token(name, "web"), cwd="/tmp/pup"); await asyncio.wait_for(pr.wait(), 40)
    got = [t.text for t in log.take()]; print("touches from the browser:", got, "delay ms", lag); await room.disconnect(); return got == ["(10,10)", "(25,5)", "(40,20)"]
if __name__ == "__main__": sys.exit(0 if asyncio.run(main()) else 1)
