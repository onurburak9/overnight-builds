"""Load everything and score policies. Used by the other evals."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import policy as Q
THR = 0.249899           # EOT_THRESHOLDS['en'] in livekit-local-inference 0.3
def load(w):
    T = json.load(open(f'{w}/turns.json')); P = json.load(open(f'{w}/p.json'))
    T = [dict(t, id=f"{t['sid']}:{t['k']}") for t in T]
    return [t for t in T if t['id'] in P], P
def run(T, pol, L=0.7, ruler='voice'):
    R = [Q.play(t, pol, L, ruler) for t in T]
    return dict(cut=np.array([r['cut'] is not None for r in R]), wasted=np.array([r['wasted'] for r in R]), delay=np.array([r['delay'] for r in R]))
def show(name, r):
    d = r['delay']
    print(f"{name:46s} cut {100*r['cut'].mean():5.1f}  wasted {100*(r['wasted']>0).mean():5.1f}  delay mean {d.mean():.2f} p50 {np.median(d):.2f} p90 {np.percentile(d,90):.2f} >1.5s {100*(d>1.5).mean():4.1f}%")
def boot(who, fn, n=1000, seed=1):
    """95% interval of fn(index array), resampling callers."""
    rng = np.random.default_rng(seed); u = np.unique(who); ix = {k: np.flatnonzero(who == k) for k in u}
    v = [fn(np.concatenate([ix[k] for k in rng.choice(u, len(u))])) for _ in range(n)]
    return np.percentile(v, [2.5, 97.5])
