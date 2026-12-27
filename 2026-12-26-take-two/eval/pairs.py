"""Pairs of different human performers playing the same piece. Writes wav + truth json."""
import sys, os, json, glob, itertools, random, numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import *
out = sys.argv[1]; N = int(sys.argv[2]); seed = int(sys.argv[3]); mode = sys.argv[4] if len(sys.argv) > 4 else 'plain'
os.makedirs(out, exist_ok=True)
rng = random.Random(seed)
pieces = []
for d in sorted(glob.glob(f'{D}/asap/Bach/Prelude/*')) + sorted(glob.glob(f'{D}/asap/Bach/Fugue/*')) + sorted(glob.glob(f'{D}/asap/Haydn/*/*')):
    p = [f for f in sorted(glob.glob(d + '/*.mid')) if 'midi_score' not in f and os.path.exists(f[:-4] + '_annotations.txt')]
    if len(p) >= 2: pieces.append(p)
rng.shuffle(pieces)
truth = []
i = 0
for P in itertools.cycle(pieces):
    if len(truth) >= N: break
    i += 1
    if i > 400: break
    a, b = rng.sample(P, 2)
    ba, bb = beats(a[:-4] + '_annotations.txt'), beats(b[:-4] + '_annotations.txt')
    if len(ba) != len(bb): continue
    k0 = 0; k1 = int(min(np.searchsorted(ba, ba[0] + 75), len(ba) - 1))
    r = (bb[k1] - bb[k0]) / (ba[k1] - ba[k0])
    if not 0.8 < r < 1.25: continue
    T = []
    for j, (f, B) in enumerate(((a, ba), (b, bb))):
        n = [[x[0] - B[k0] + 1, x[1] - B[k0] + 1, *x[2:]] for x in load_midi(f) if B[k0] - .05 <= x[0] < B[k1]]
        m = [(k, float(B[k] - B[k0] + 1)) for k in range(k0, k1)]
        T.append([n, m])
    edits = []
    if mode == 'edits':
        n, m = T[1]; c = len(m)
        t = m[int(c * rng.uniform(.25, .4))][1]; back = rng.uniform(1.2, 7)
        n, m = add_restart(n, m, t, back, rng.uniform(.1, .9)); edits.append(['restart', t, back])
        t2 = t + back + rng.uniform(12, 18); gap = rng.uniform(3, 6)       # a skipped bit
        cut = [x for x in n if not t2 <= x[0] < t2 + gap]
        n = [[x[0] - gap, x[1] - gap, *x[2:]] if x[0] >= t2 + gap else [x[0], min(x[1], t2), *x[2:]] for x in cut]
        m = [(k, x - gap if x >= t2 + gap else x) for k, x in m if not t2 <= x < t2 + gap]; edits.append(['skip', t2, gap])
        T[1] = [n, m]
    q = len(truth)
    for j in (0, 1):
        y = render(T[j][0], rng.choice(['guitar-acoustic', 'guitar-nylon']), rng.uniform(.3, 1.6), rng.uniform(.05, .5), rng.uniform(15, 30), rng.choice(['pink', 'white']), rng.randrange(1 << 30))
        sf.write(f'{out}/{q:02d}{"ab"[j]}.wav', y, SR)
    truth.append(dict(id=q, piece='/'.join(a.split('/')[-4:-1]), a=T[0][1], b=T[1][1], edits=edits, ratio=round(r, 3)))
json.dump(truth, open(f'{out}/truth.json', 'w'))
print(len(truth), 'pairs')
