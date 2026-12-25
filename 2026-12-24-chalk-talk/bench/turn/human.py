"""The same question on real people reading aloud (the two English clips in the zipformer download): cut at each word start, is it "finished"?
abrupt cuts, not real hesitations. python bench/turn/human.py /tmp/models/sherpa-onnx-zipformer-small-en-2023-06-26/test_wavs/{0,1}.wav"""
import numpy as np, sherpa_onnx as so, av, glob, sys, time
from livekit.local_inference import EOT
M="/tmp/models/sherpa-onnx-zipformer-small-en-2023-06-26/"
asr=so.OfflineRecognizer.from_transducer(encoder=M+"encoder-epoch-99-avg-1.int8.onnx",decoder=M+"decoder-epoch-99-avg-1.int8.onnx",joiner=M+"joiner-epoch-99-avg-1.int8.onnx",tokens=M+"tokens.txt",num_threads=4)
def load(f):
    c=av.open(f); r=av.AudioResampler(format="s16",layout="mono",rate=16000); o=[]
    for fr in c.decode(audio=0): o+=[g.to_ndarray().ravel() for g in r.resample(fr)]
    return np.concatenate(o)
e=EOT()
for f in sys.argv[1:]:
    x=load(f); x=x[:16000*40]; s=asr.create_stream(); s.accept_waveform(16000,x.astype(np.float32)/32768); asr.decode_stream(s); r=s.result
    W=[]
    for t,w in zip(r.timestamps,r.tokens):
        if w.startswith((" ","▁")) or not W: W.append([t,w.strip(" ▁")])
        else: W[-1][1]+=w
    print(f.split('/')[-1],round(len(x)/16000,1),"s",len(W),"words:",r.text[:160])
    out=[]
    for t,w in W[2:]:
        k=int((t-0.02)*16000); y=x[max(0,k-80000):k]; tail=np.random.default_rng(0).normal(0,max(8,np.percentile(np.abs(x),10)),4800)
        z=np.concatenate([y,tail]).astype(np.int16); out.append(e.predict(z[-32000:].copy(),len(z)))
    out=np.array(out); print("  mid-sentence cuts called finished: %d/%d, median p %.2f"%((out>=.25).sum(),len(out),np.median(out)), "| whole clip p %.2f"%e.predict(np.concatenate([x,tail]).astype(np.int16)[-32000:].copy(),len(x)))
