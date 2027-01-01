"""The same on your own recordings, on your machine: nothing leaves it. A two-channel WAV a call, caller on the left and agent on the right (--swap turns them round).
For each call: how long the agent wanted to speak, how much of that LiveKit would have kept it silent, as it comes and with the gate, and where. The replay assumes the agent wanted to speak when it did in the recording,
so a call where LiveKit already kept the agent quiet shows too little; listen to the moments it lists. usage: own_calls.py [--swap] [--outbound] CALL.wav..."""
import sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
from evals.gate import loud
from evals.mix import SR, T, pcm, vad
from evals.sim import sim
def read(p, swap):
    x, sr = sf.read(p, dtype='float32'); 
    if x.ndim != 2 or x.shape[1] != 2: raise SystemExit(f'{p}: needs two channels, caller and agent')
    x = resample_poly(x, SR, sr, axis=0) if sr != SR else x; return pcm(x[:, int(swap)]), pcm(x[:, 1 - int(swap)])
def sentences(a):
    out = []
    for s, e in T.segments(vad(a)):
        if out and s - out[-1][1] < .8: out[-1][1] = e
        else: out.append([s, e])
    return [t for t in out if t[1] - t[0] >= 1]
def report(p, swap=False, outbound=False):
    c, a = read(p, swap); q, db = vad(c), loud(c); s = dict(talk=sentences(a), put=[]); w = 0. if outbound else 3.; A = sim(s, q, db, None, w); B = sim(s, q, db, {}, w, greet=1, back=1.); t = sum(y - x for x, y in s['talk'])
    print(f"{p}: agent speaks {t:.0f} s | silent as it comes {sum(z['silent'] for z in A):.0f} s, with the gate {sum(z['silent'] for z in B):.0f} s")
    for (x, y), m, n in zip(s['talk'], A, B):
        if m['silent'] > 1 or n['silent'] > 1: print(f"   {int(x // 60)}:{x % 60:04.1f} to {int(y // 60)}:{y % 60:04.1f}  silent {m['silent']:.1f} s as it comes, {n['silent']:.1f} s with the gate")
    return A, B
if __name__ == '__main__':
    F = [x for x in sys.argv[1:] if not x.startswith('--')]
    if not F: raise SystemExit(__doc__)
    for p in F: report(p, '--swap' in sys.argv, '--outbound' in sys.argv)
