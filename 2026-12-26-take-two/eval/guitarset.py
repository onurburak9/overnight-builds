"""GuitarSet (real acoustic guitar, six players, a mic in a room; CC BY 4.0) out of MT3's public tfrecords.
eval/guitarset.py SHARDDIR OUT : OUT/<id>.wav at 11025 Hz and OUT/index.json with every note's time and pitch."""
import sys, os, struct, io, json, glob, numpy as np, soundfile as sf
from scipy.signal import resample_poly
from multiprocessing import Pool
def varint(b, i):
    r = s = 0
    while True:
        c = b[i]; i += 1; r |= (c & 127) << s; s += 7
        if c < 128: return r, i
def fields(b):
    i = 0
    while i < len(b):
        k, i = varint(b, i); w = k & 7
        if w == 0: v, i = varint(b, i)
        elif w == 1: v = b[i:i + 8]; i += 8
        elif w == 5: v = b[i:i + 4]; i += 4
        else: n, i = varint(b, i); v = b[i:i + n]; i += n
        yield k >> 3, v
def records(p):
    with open(p, 'rb') as f:
        while (h := f.read(12)) and len(h) == 12: yield f.read(struct.unpack('<Q', h[:8])[0]); f.read(4)
def example(b):
    o = {}
    for _, feats in fields(b):
        for _, e in fields(feats):
            d = dict(fields(e)); k = d[1].decode(); v = d.get(2, b'')
            for t, w in fields(v): o[k] = [x for _, x in fields(w)] if t == 1 else w
    return o
def notes(ns):
    out = []
    for k, v in fields(ns):
        if k == 8:                                         # NoteSequence.notes
            d = dict(fields(v)); g = lambda q: struct.unpack('<d', d[q])[0] if q in d else 0.
            out.append([round(g(3), 3), round(g(4), 3), d.get(1, 0), d.get(2, 0)])
    return sorted(out)
def one(a):
    p, out = a; R = []
    for r in records(p):
        x = example(r)
        if not R and 'v' in sys.argv: print({k: (len(v), len(v[0]) if isinstance(v, list) and v else 0) for k, v in x.items()})
        s = notes(x['sequence'][0]); i = x['id'][0].decode() if 'id' in x else str(len(R)); y, sr = sf.read(io.BytesIO(x['audio'][0])); y = y if y.ndim == 1 else y.mean(1)
        n = os.path.basename(i).replace('.', '_'); from math import gcd; g = gcd(sr, 11025)
        sf.write(f'{out}/{n}.wav', resample_poly(y, 11025 // g, sr // g), 11025); R.append(dict(id=n, dur=len(y) / sr, notes=s))
    return R
if __name__ == '__main__':
    os.makedirs(sys.argv[2], exist_ok=True)
    with Pool(4) as p: R = sum(p.map(one, [(f, sys.argv[2]) for f in sorted(glob.glob(sys.argv[1] + '/*tfrecord*'))], chunksize=1), [])
    json.dump(sorted(R, key=lambda r: r['id']), open(sys.argv[2] + '/index.json', 'w')); print(len(R), [r['id'] for r in R[:8]], round(sum(r['dur'] for r in R) / 60), 'min')
