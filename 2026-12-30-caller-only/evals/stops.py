"""Who stops the agent? LiveKit's rule (a voice lasting `min_duration` while the agent speaks), replayed on the detector's output.
False stop: the agent stops inside one of its sentences while the caller has said nothing for a second. Kept: the caller speaks over it and it stops within 1.5 s
of their first sound; a stop the background had already caused doesn't count as kept."""
import collections, json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np
from lib import turns as T
F = T.FRAME; WITHIN = 1.5
def fires(p, on=.5, dur=.5, off=None):
    """Times at which LiveKit would stop a speaking agent, one a stretch of voice: [(when, start, end)]"""
    out = []
    for a, b in T.segments(p, on, max(.01, on - .15) if off is None else off):
        if b - a + T.MIN_SILENCE >= dur: out.append((a + max(dur, T.MIN_SPEECH) + F, a, b))     # older rule: counts the trailing silence, which LiveKit's stream doesn't; sim.py has it right
    return out
def warmed(s, f, warm=3.0):
    """LiveKit ignores interruptions for the first 3 s the agent speaks in a call (`aec_warmup_duration`). A voice still going when that ends stops it then."""
    if not s['talk']: return [t for t, *_ in f]
    a = s['talk'][0][0]; z = a + warm; return [max(t, z) if a < t < z else t for t, _, b in f if not (a < t < z) or b + T.MIN_SILENCE > z]
def score(s, stops):
    """stops: times. -> (sentences free of the caller, stopped, seconds) and [(utterance seconds, delay or None, spoiled)]"""
    put = s['put']; n = bad = 0; sec = 0; kept = []
    for a, b in s['talk']:
        ins = [u for u in put if a <= u['a'] < b]
        lim = min([u['a'] for u in ins] + [b]); hit = [t for t in stops if a < t < lim]
        if not ins:
            n += 1; bad += bool(hit); sec += b - a
        for u in ins[:1]:
            d = [t - u['a'] for t in stops if u['a'] <= t <= u['a'] + WITHIN]; kept.append((u['b'] - u['a'], None if hit or not d else min(d), bool(hit)))
    return n, bad, sec, kept
def total(S, f):
    n = bad = 0; sec = 0; K = []
    for s in S: a, b, c, k = score(s, f(s)); n += a; bad += b; sec += c; K += k
    ok = [d for _, d, _ in K if d is not None]; L = [(l, d) for l, d, _ in K]
    return dict(n=n, false=100 * bad / max(1, n), k=len(K), kept=100 * len(ok) / max(1, len(K)), delay=float(np.median(ok)) if ok else None, missed=100 * np.mean([d is None and not x for _, d, x in K]) if K else 0,
                short=100 * np.mean([d is not None for l, d in L if l < .5] or [0]), long=100 * np.mean([d is not None for l, d in L if l >= .5] or [0]), nshort=sum(l < .5 for l, _ in L))
if __name__ == '__main__':
    d, v = sys.argv[1:3]; S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] == (sys.argv[3] if len(sys.argv) > 3 else 'tune')]
    import os
    for name in sorted(os.listdir(v)):
        P = {s['id']: np.load(f"{v}/{name}/{s['id']}.npy") for s in S if os.path.exists(f"{v}/{name}/{s['id']}.npy")}
        for kind in ('clean', 'tv', 'person', 'noise'):
            X = [s for s in S if s['kind'] == kind and s['id'] in P]
            if len(X) < 45: continue
            r = total(X, lambda s: [t for t, *_ in fires(P[s['id']])]); print(f"{name:14} {kind:7} sentences {r['n']:4} stopped for nothing {r['false']:5.1f}%  interruptions {r['k']} kept {r['kept']:5.1f}% (short {r['short']:.0f}% of {r['nshort']}) delay {r['delay']}", end='  ')
            print('by level', [round(total([s for s in X if s['down'] == l], lambda s: [t for t, *_ in fires(P[s['id']])])['false']) for l in (0, 6, 12, 18, 24)] if kind != 'clean' else '')
