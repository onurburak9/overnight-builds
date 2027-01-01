"""The drop-in's own Bar, replayed on every scene, for calls where LiveKit has its 3 s warm-up (inbound) and where it has none (outbound phone calls).
Four numbers a kind: agent sentences stopped for nothing, real interruptions kept, how long the caller's turn stays open after their last word, caller voice held back in their own turn.
usage: replay.py MIX_DIR HEAR_DIR SPLIT [name=value,... ...]     each argument is one set of Bar options; 'off' is LiveKit's defaults"""
import json, os, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np
from calleronly.gate import Bar
from evals.gate import loud
from evals.stops import F, fires, total, warmed
from lib import turns as T
def states(s, n, think=.5):
    st = np.array(['listening'] * n, dtype=object)
    for a, b in s['talk']: st[max(0, int((a - think) / F)):int(a / F)] = 'thinking'; st[int(a / F):int(b / F) + 1] = 'speaking'
    return st
def play(p, db, st, kw):
    """-> the detector's output with held frames silenced, which frames were held"""
    if kw is None: return p, np.zeros(len(p), bool)
    b = Bar(**kw); ok = np.array([b.step(d, s, q >= .5) for d, s, q in zip(db.tolist(), st, p.tolist())]); return np.where(ok, p, 0), ~ok
def ends(s, p):
    """After the caller's last word before the agent speaks: seconds until the detector says silence. None: still a voice when the recorded agent began."""
    seg = T.segments(p); out = []
    for a, _ in s['talk']:
        c = [y for x, y in s['caller'] if y <= a + .1]
        if not c or a - c[-1] > 6 or a - c[-1] < .35: continue
        e = c[-1]; over = [y for x, y in seg if x < e + .2 and y > e - .1]; t = (max(over) - e if over else 0) + T.MIN_SILENCE; t = max(t, T.MIN_SILENCE); later = [x for x, y in seg if e + t - .3 < x < a]
        out.append(None if e + t > a + .2 or later else t)
    return out
def one(a):
    s, d, v, K = a; p = np.load(f"{v}/off-mix/{s['id']}.npy"); z = np.load(f"{d}/{s['id']}.npz"); db, cl = loud(z['mix']), loud(z['clean']); n = min(len(p), len(db)); p, db, cl = p[:n], db[:n], cl[:n]; st = states(s, n); own = np.zeros(n, bool)
    for x, y in s['caller']: own[int(x / F):int(y / F)] = True
    own &= (st == 'listening') & (cl > 40); out = []
    for kw in K:
        q, held = play(p, db, st, kw); f = fires(q); out.append(dict(inb=warmed(s, f), outb=[t for t, *_ in f], end=ends(s, q), short=sum(any(x + .3 < b2 < y - .3 for _, b2 in T.segments(q)) for x, y in s['caller']), nseg=len(s['caller']), held=int((held & own).sum()), own=int(own.sum())))
    return s['id'], out
def parse(x): return None if x == 'off' else {k: None if v == 'None' else float(v) if '.' in v else int(v) for k, v in (y.split('=') for y in x.split(',') if y)}
def table(S, R, i, kinds=('clean', 'tv', 'person', 'noise')):
    o = []
    for k in kinds:
        X = [s for s in S if s['kind'] == k]; a, b = (total(X, lambda s: R[s['id']][i][w]) for w in ('inb', 'outb')); e = [t for s in X for t in R[s['id']][i]['end']]; h = sum(R[s['id']][i]['held'] for s in X) / max(1, sum(R[s['id']][i]['own'] for s in X))
        o.append(f"{k} in {a['false']:3.0f}/{a['kept']:3.0f} out {b['false']:3.0f}/{b['kept']:3.0f} open {100 * np.mean([t is None for t in e]):3.0f}% held {100 * h:2.0f}% split {100 * sum(R[s['id']][i]['short'] for s in X) / sum(R[s['id']][i]['nseg'] for s in X):2.0f}%")
    return ' | '.join(o)
def go(S, d, v, K):
    with mp.get_context('fork').Pool(4) as p: return dict(p.imap_unordered(one, [(s, d, v, K) for s in S], chunksize=4))
if __name__ == '__main__':
    d, v, sp, *A = sys.argv[1:]; S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] == sp]; K = [parse(x) for x in A]; R = go(S, d, v, K)
    print(sp, 'stopped for nothing % / interruptions kept %; turn still open when the agent spoke; caller voice held in own turn')
    for i, x in enumerate(A): print(f'{x:34}', table(S, R, i))
