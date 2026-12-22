"""Say the parser's test questions out loud (Piper, many voices), hear them back (Whisper base.en), and parse what was heard.
The typed versions all pass, so every miss here is the cost of speech. Needs sherpa-onnx models in /tmp/voice."""
import json,re,os,subprocess,sys,glob
import numpy as np,sherpa_onnx as so
from concurrent.futures import ThreadPoolExecutor
T=glob.glob('/tmp/voice/tts/*/')[0];A=glob.glob('/tmp/voice/asr/*/')[0]
src=open('/tmp/night/tests/ask.test.js').read();src=src[src.index('const ok='):src.index('const bad')]
Q=json.loads(subprocess.run(['node','-e',src+';console.log(JSON.stringify(ok))'],capture_output=True,text=True,check=True).stdout)
if len(sys.argv)>1: Q=json.load(open(sys.argv[1])) # a held-out list: [[text, lead, minutes left, who], ...]
SEED=int(os.environ.get('SEED',3))
def spoken(t):
    t=re.sub(r'(\d{2,3})-(\d{2,3})',r'\1 to \2',t);t=re.sub(r'\bQ(\d)',r'Q \1',t)
    t=re.sub(r'\b0:(\d\d)\b',r'\1 seconds',t);t=re.sub(r'(\d+):0(\d)',r'\1 oh \2',t);t=re.sub(r'(\d+):(\d\d)',r'\1 \2',t)
    return t.replace('w/','with').replace(' pt ',' point ').replace('-pt',' point').replace(' min ',' minutes ').replace(' mins',' minutes')
tts=so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(model=glob.glob(T+'*.onnx')[0],tokens=T+'tokens.txt',data_dir=T+'espeak-ng-data'),num_threads=4)))
asr=so.OfflineRecognizer.from_whisper(encoder=glob.glob(A+'*encoder*')[0],decoder=glob.glob(A+'*decoder*')[0],tokens=glob.glob(A+'*tokens.txt')[0],num_threads=2,language='en')
def to(x,a,b): n=int(len(x)*b/a);return np.interp(np.arange(n)*a/b,np.arange(len(x)),x).astype(np.float32)
def low(x,sr,hz): f=np.fft.rfft(x);f[np.fft.rfftfreq(len(x),1/sr)>hz]=0;return np.fft.irfft(f,len(x)).astype(np.float32)
def phone(x,sr,rng): # 300-3400 Hz, 8 kHz mu-law, with hiss 20 dB down
    f=np.fft.rfft(x);h=np.fft.rfftfreq(len(x),1/sr);f[(h<300)|(h>3400)]=0;y=to(np.fft.irfft(f,len(x)).astype(np.float32),sr,8000)
    y=y+rng.normal(0,np.sqrt((y**2).mean())*.1,len(y));y=np.clip(y/abs(y).max(),-1,1);m=np.sign(y)*np.log1p(255*abs(y))/np.log(256);m=np.round(m*127)/127
    return to((np.sign(m)*(256**abs(m)-1)/255).astype(np.float32),8000,16000)
def hear(x):
    s=asr.create_stream();s.accept_waveform(16000,x);asr.decode_stream(s);return s.result.text.strip()
rng=np.random.default_rng(SEED);W=[]
for i,q in enumerate(Q):
    g=tts.generate(spoken(q[0]),sid=int(rng.integers(0,900)),speed=1.0);x=np.array(g.samples,np.float32);x=np.r_[np.zeros(g.sample_rate//4),x,np.zeros(g.sample_rate//4)].astype(np.float32);sr=g.sample_rate
    W.append((to(low(x,sr,7500),sr,16000),phone(x,sr,rng)))
with ThreadPoolExecutor(2) as ex: H={k:list(ex.map(hear,[w[j] for w in W])) for j,k in enumerate(('clear','phone'))}
json.dump(dict(q=Q,heard=H),open(sys.argv[2] if len(sys.argv)>2 else '/tmp/voice/heard.json','w'),indent=0)
