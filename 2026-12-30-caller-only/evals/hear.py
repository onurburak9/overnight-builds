"""Every scene through one filter, then LiveKit's own voice detector. Saves the detector's probability for each 32 ms (time = when it is known).
usage: hear.py MIX_DIR FILTER OUT_DIR [mix|clean] [split]     FILTER: off, agc (LiveKit's automatic gain, on by default), webrtc, rnnoise, dtln, gtcrn, dpdfnet2; a+b chains them"""
import json, os, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp
import numpy as np
from scipy.signal import resample_poly
def chain(name):
    from lib.filters import MAKE, WebRTC
    return [WebRTC(ns=False, agc=True) if n == 'agc' else MAKE[n]() for n in name.split('+')]
def through(x, name):
    for f in chain(name):
        up = f.rate // 16000; y = x if up == 1 else resample_poly(x.astype(np.float32), up, 1).clip(-32768, 32767).astype(np.int16)
        y = np.concatenate([f.feed(y[i:i + f.hop]) for i in range(0, len(y), f.hop)]); x = y if up == 1 else resample_poly(y.astype(np.float32), 1, up).clip(-32768, 32767).astype(np.int16)
    return x
def one(a):
    d, i, name, out, key = a; from evals.mix import vad; p = f'{out}/{i}.npy'
    if not os.path.exists(p): np.save(p, vad(through(np.load(f'{d}/{i}.npz')[key], name)))
if __name__ == '__main__':
    d, name, out = sys.argv[1:4]; key = sys.argv[4] if len(sys.argv) > 4 else 'mix'; sp = sys.argv[5] if len(sys.argv) > 5 else ''
    os.makedirs(out, exist_ok=True); S = [s for s in json.load(open(f'{d}/scenes.json')) if sp in ('', s['split'])]
    if not set(name.split('+')) <= {'off', 'agc', 'webrtc'}: S = [s for s in S if s['kind'] != 'clean']
    with mp.get_context('spawn').Pool(int(os.environ.get('N', 4))) as p: p.map(one, [(d, s['id'], name, out, key) for s in S], chunksize=6)
    print(name, key, len(S))
