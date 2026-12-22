"""call.py against a real local LiveKit server: a pretend callee joins the room over WebRTC, talks in a synthetic voice and
records what the agent says. Real: server, dispatch, agent, audio both ways, voice detection, speech to text. Pretend: the phone network.
Needs livekit-server (a release binary) and the sherpa-onnx models: python3 scripts/call_e2e.py /tmp/lks/livekit-server /tmp/voice [scenario ...]"""
import asyncio,json,os,pathlib,subprocess,sys,tempfile,time
import numpy as np
R=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
SERVER,VOICE=sys.argv[1:3];PORT=int(os.environ.get('E2E_PORT','7880'))
os.environ.update(LIVEKIT_URL=f'ws://127.0.0.1:{PORT}',LIVEKIT_API_KEY='devkey',LIVEKIT_API_SECRET='secret'*6,DROPIN_STATE=tempfile.mkdtemp(),DROPIN_MINUTE=os.environ.get('E2E_MINUTE','0.02'),NO_PROXY='127.0.0.1,localhost',no_proxy='127.0.0.1,localhost')
for k in('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY'): os.environ.pop(k,None)
import sherpa_onnx as so
from livekit import rtc,api
from livekit.agents import AgentServer,JobExecutorType,stt,tts,utils
import call
T=pathlib.Path(VOICE)/'vits-piper-en_US-libritts_r-medium';A=pathlib.Path(VOICE)/'sherpa-onnx-whisper-base.en'
PIPER=so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(model=str(next(T.glob('*.onnx'))),tokens=str(T/'tokens.txt'),data_dir=str(T/'espeak-ng-data')),num_threads=2)))
WHISPER=so.OfflineRecognizer.from_whisper(encoder=str(A/'base.en-encoder.int8.onnx'),decoder=str(A/'base.en-decoder.int8.onnx'),tokens=str(A/'base.en-tokens.txt'),num_threads=2)
def speak(text,voice,speed=1.):
    g=PIPER.generate(text,sid=voice,speed=speed);return np.asarray(g.samples,dtype=np.float32),g.sample_rate
def hear(x,rate):
    if len(x)<rate*.1: return ''
    s=WHISPER.create_stream();s.accept_waveform(rate,x);WHISPER.decode_stream(s);t=s.result.text.strip();return '' if t.startswith(('[','(')) else t
def pcm(x): return (np.clip(x,-1,1)*32767).astype(np.int16)
class LocalSTT(stt.STT):
    def __init__(self): super().__init__(capabilities=stt.STTCapabilities(streaming=False,interim_results=False))
    async def _recognize_impl(self,buffer,*,language=None,conn_options=None):
        f=rtc.combine_audio_frames(buffer);x=np.frombuffer(f.data,dtype=np.int16).astype(np.float32)/32768
        return stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT,alternatives=[stt.SpeechData(language='en',text=await asyncio.to_thread(hear,x,f.sample_rate))])
DOWN=[False]
class LocalTTS(tts.TTS):
    def __init__(self): super().__init__(capabilities=tts.TTSCapabilities(streaming=False),sample_rate=22050,num_channels=1)
    def synthesize(self,text,*,conn_options=None): return Say(tts=self,input_text=text,conn_options=conn_options)
class Say(tts.ChunkedStream):
    async def _run(self,out):
        if DOWN[0]: raise RuntimeError('pretend outage')
        x,r=await asyncio.to_thread(speak,self.input_text,0);out.initialize(request_id=utils.shortuuid(),sample_rate=r,num_channels=1,mime_type='audio/pcm');out.push(pcm(x).tobytes());out.flush()
call.models=lambda:dict(stt=LocalSTT(),tts=LocalTTS())
def phone(x,r):
    """What a phone line leaves of a voice: 8 kHz, 300 to 3,400 Hz, mu-law."""
    from scipy.signal import resample_poly,butter,sosfilt
    y=resample_poly(x,8000,r);y=sosfilt(butter(4,[300,3400],'band',fs=8000,output='sos'),y);y=y/max(.01,np.abs(y).max())*.6
    m=np.sign(y)*np.log1p(255*np.abs(y))/np.log(256);m=np.round(m*127)/127;y=np.sign(m)*(256**np.abs(m)-1)/255;return resample_poly(y,3,1).astype(np.float32)      # 24 kHz
class Callee:
    """Joins as the phone. script: a list of lines; the first is said on answering, each next one after the agent stops talking.
    A number waits that many seconds first; 'cut:' speaks over the agent; 'bye' hangs up; [] says nothing."""
    def __init__(self,script,voice): self.script,self.voice=script,voice;self.got=[];self.last=0.;self.t={};self.gone=asyncio.Event()
    async def join(self,room,who):
        self.room=rtc.Room();self.t0=time.monotonic()
        self.room.on('track_subscribed',lambda tr,*_:asyncio.ensure_future(self.listen(tr)) if tr.kind==rtc.TrackKind.KIND_AUDIO else None);self.room.on('disconnected',lambda *_:self.gone.set())
        tok=api.AccessToken().with_identity(who).with_grants(api.VideoGrants(room_join=True,room=room)).to_jwt();await self.room.connect(os.environ['LIVEKIT_URL'],tok)
        self.src=rtc.AudioSource(24000,1);await self.room.local_participant.publish_track(rtc.LocalAudioTrack.create_audio_track('mic',self.src),rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE));self.t0=time.monotonic();self.task=asyncio.ensure_future(self.run())
    async def listen(self,tr):
        async for e in rtc.AudioStream(tr,sample_rate=16000,num_channels=1):
            x=np.frombuffer(e.frame.data,dtype=np.int16).astype(np.float32)/32768;self.got.append(x)
            if np.sqrt((x**2).mean())>.01: self.last=time.monotonic();self.t.setdefault('agent first sound',self.last-self.t0)
    async def say(self,text):
        x=phone(*speak(text,self.voice));x=np.concatenate([x,np.zeros(12000,np.float32)]);n=480
        for i in range(0,len(x)-n,n): await self.src.capture_frame(rtc.AudioFrame(pcm(x[i:i+n]).tobytes(),24000,1,n))
        await self.src.wait_for_playout()
    async def run(self):
        try:
            mark0=time.monotonic()
            for i,s in enumerate(self.script):
                if isinstance(s,(int,float)): await asyncio.sleep(s);continue
                if s.startswith('key:'):
                    while self.last<time.monotonic()-60: await asyncio.sleep(.05)
                    await asyncio.sleep(1);await self.room.local_participant.publish_dtmf(code=int(s[4:]),digit=s[4:]);continue
                if s.startswith('now:'):
                    while (self.last<mark0 or time.monotonic()-self.last<.9) and not self.gone.is_set(): await asyncio.sleep(.05)
                    x=phone(*speak(s[4:],self.voice));n=480
                    for i0 in range(0,len(x)-n,n): await self.src.capture_frame(rtc.AudioFrame(pcm(x[i0:i0+n]).tobytes(),24000,1,n))
                    await self.src.wait_for_playout();await self.room.disconnect();return      # hangs up on the last word
                if s=='bye': await self.room.disconnect();return
                mark=mark0=time.monotonic()
                if s.startswith('cut:'):
                    while self.last<mark and not self.gone.is_set(): await asyncio.sleep(.02)
                    await asyncio.sleep(.6);await self.say(s[4:]);continue
                if i:
                    while (self.last<mark or time.monotonic()-self.last<.9) and not self.gone.is_set(): await asyncio.sleep(.05)
                if self.gone.is_set(): return
                await self.say(s)
        except Exception as e: self.err=repr(e)
RING="LAL at GS is worth turning on: 5:20 left in the 4th quarter."
# name: (each answered call's script, or how the phone answered), what the agent must end with, and a check on the log
S={
 'got it':(['Hello?','Okay, got it, thanks.'],),
 'says nothing':([],),
 'asks the score':(['Hello?',"Who's winning?",'Okay thanks.'],),
 'say again':(['Yeah, hello?','Sorry, what was that?','Got it.'],),
 'call back':(['Hello?','Can you call me back in five minutes?'],['Hello?','Okay, turning it on.']),
 'stop':(['Hello?','Please stop calling me tonight.'],),
 'cuts in':(['Hello?','cut:Okay okay, got it, thanks.'],),
 'voicemail twice':(["Hi, you've reached Sam. I can't come to the phone right now. Please leave a message after the tone."],["Hi, you've reached Sam. I can't come to the phone right now. Please leave a message after the tone."]),
 'late voicemail':([3,"Your call has been forwarded to an automated voice messaging system. The person is not available."],['Hello?','Thanks, bye.']),
 'screened':(["Hi, if you record your name and reason for calling, I'll see if this person is available.",3,'Hello?','Okay, thanks.'],),
 'talkative person':(["Hey there, sorry, I was just in the kitchen making dinner for everybody, who is it?"],["Hello, who is this?","Oh okay, thanks."]),
 'no answer, then yes':('no answer',['Hello?','Got it.']),
 'declined':('declined',),
 'hangs up':(['Hello?',.2,'bye'],),
 'presses 9':(['Hello?','key:9'],),
 'slow hello':([2.6,'Yeah, hello?','Got it, thanks.'],),
 'stop and hangs up':(['Hello?','now:Stop calling me tonight.'],),
 'voice service down':(['Hello?'],),
 'mumbles':(['Hello?','The dog is outside in the garden.','My sister bought a new red bicycle.'],),
}
EXPECT={'got it':'end','says nothing':'end','asks the score':'end','say again':'end','call back':'end','stop':'mute','cuts in':'end','voicemail twice':'end','late voicemail':'end','screened':'end','talkative person':'end','no answer, then yes':'end','declined':'end','hangs up':'end','mumbles':'end','presses 9':'mute','slow hello':'end','stop and hangs up':'mute','voice service down':'end'}
POPS={'says nothing','voicemail twice','declined','hangs up','voice service down'}      # nobody heard it: the computer must say so
async def main():
    names=sys.argv[3:] or list(S);voice=int(os.environ.get('E2E_VOICE','40'));out={}
    srv=subprocess.Popen([SERVER,'--dev','--bind','127.0.0.1','--port',str(PORT),'--rtc.tcp_port',str(PORT+1),'--udp-port',str(PORT+2),'--node-ip','127.0.0.1','--keys','devkey: '+'secret'*6],stdout=open(f'/tmp/lk{PORT}.log','w'),stderr=subprocess.STDOUT)
    await asyncio.sleep(1.5);cur={}
    async def dial(ctx,who):
        k=len(cur['calls']);p=S[cur['name']];x=p[min(k,len(p)-1)]
        if isinstance(x,str): cur['calls'].append(x);return x
        c=Callee(x,voice);cur['calls'].append(c);await c.join(ctx.room.name,who);return 'answered'
    call.dial=dial;call.popup=lambda t:cur['pop'].append(t)
    async def job(ctx):
        d=json.loads(ctx.job.metadata);await ctx.connect();t=time.monotonic()
        try: cur['end']=await call.ring_phone(ctx,d['text'],d['sent'],lambda who,what:cur['log'].append([round(time.monotonic()-t,2),who,what]))
        except Exception as e: cur['end']=f'crash {e!r}'
        finally: cur['done'].set();await asyncio.sleep(2);await ctx.delete_room();ctx.shutdown()
    s=AgentServer(job_executor_type=JobExecutorType.THREAD,num_idle_processes=1,load_threshold=float('inf'),load_fnc=lambda *_:0.);s.rtc_session(job,agent_name=call.AGENT);w=asyncio.ensure_future(s.run(devmode=True));await asyncio.sleep(2)
    for n in names:
        (call.STATE/'muted').unlink(missing_ok=True);cur.clear();DOWN[0]=n=='voice service down';cur.update(name=n,calls=[],log=[],end=None,pop=[],done=asyncio.Event());t=time.monotonic();ok=await call.send(RING);took=time.monotonic()-t
        try: await asyncio.wait_for(cur['done'].wait(),100)
        except asyncio.TimeoutError: cur['end']='never ended'
        said=[hear(np.concatenate(c.got),16000) if isinstance(c,Callee) and c.got else '' for c in cur['calls']]
        out[n]=dict(taken=ok,dispatch_s=round(took,2),end=cur['end'],calls=len(cur['calls']),first_sound_s=[round(c.t['agent first sound'],2) if isinstance(c,Callee) and c.t else None for c in cur['calls']],log=cur['log'],callee_heard=said)
        good=cur['end']==EXPECT[n] and len(cur['pop'])==(n in POPS);out[n].update(popups=len(cur['pop']),ok=good);print('OK ' if good else 'BAD',n,'->',cur['end'],len(cur['calls']),'calls',len(cur['pop']),'pop-ups',flush=True)
        for l in cur['log']: print('     ',*l,flush=True)
        print('      callee heard:',said,flush=True)
    p=os.environ.get('E2E_OUT')
    if p: json.dump(out,open(p,'w'),indent=1)
    w.cancel();srv.terminate();os._exit(0)
asyncio.run(main())
