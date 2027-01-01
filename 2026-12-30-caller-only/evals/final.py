"""The frozen choice on callers never used before, once. Intervals: 2,000 resamplings of whole callers. usage: final.py MIX_DIR HEAR_DIR SPLIT OUT.json"""
import collections, json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np
from evals.sim import go, parse
ARMS = {'LiveKit as it comes': 'off', "LiveKit's own settings": 'off,on=0.95,back=0.5,greet=2', 'the gate': 'greet=1,back=1.0'}
def pack(r):
    """caller -> [silent seconds, seconds, free sentences, stopped, late, interruptions, kept]"""
    d = collections.defaultdict(lambda: np.zeros(7))
    for x in r: d[x['who']] += [x['silent'], x['sec'], 1, x['stop'], x['late'] is None or x['late'] > 1, 0, 0] if x['free'] else [0, 0, 0, 0, 0, 1, x['kept']]
    return d
NAMES = ('silent', 'stopped', 'late', 'kept')
def rates(z): return np.array([z[..., 0] / z[..., 1], z[..., 3] / z[..., 2], z[..., 4] / z[..., 2], z[..., 6] / np.maximum(1, z[..., 5])]) * 100
if __name__ == '__main__':
    d, v, sp, dest = sys.argv[1:5]; S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] == sp]; R = go(S, d, v, [parse(x) for x in ARMS.values()]); g = np.random.default_rng(7); W = sorted({s['who'] for s in S}); I = g.integers(0, len(W), (2000, len(W))); J = {}; Z = {}
    print(f'{sp}: {len(W)} callers, {len(S)} calls. % [95% interval]')
    for k in dict.fromkeys(s['kind'] for s in S):
        for io in ('in', 'out'):
            for i, a in enumerate(ARMS):
                p = pack([y for s in S if s['kind'] == k for y in R[s['id']][i][io]]); m = np.stack([p[w] if w in p else np.zeros(7) for w in W]); Z[k, io, a] = m; est = rates(m.sum(0)); lo, hi = np.nanpercentile(rates(m[I].sum(1)), (2.5, 97.5), axis=1)
                J[f'{k}|{io}|{a}'] = dict(n=int(m[:, 2].sum()), k=int(m[:, 5].sum()), **{n: [round(float(q), 1) for q in (e, l, h)] for n, e, l, h in zip(NAMES, est, lo, hi)})
                print(f"{k:7}{io:4}{a:24} n {int(m[:, 2].sum()):3}/{int(m[:, 5].sum()):3} " + '  '.join(f'{n} {e:3.0f} [{l:.0f} to {h:.0f}]' for n, e, l, h in zip(NAMES, est, lo, hi)))
    for io in ('in', 'out') if ('tv', 'in', 'the gate') in Z else ():
        b, c, x = (Z['tv', io, a] for a in ARMS); r = rates(x[I].sum(1))[0] / rates(c[I].sum(1))[0]; print(io, 'TV: silence, gate against the best settings', round(float(rates(x.sum(0))[0] / rates(c.sum(0))[0]), 2), np.round(np.percentile(r, (2.5, 97.5)), 2))
        b, c, x = (Z['clean', io, a] for a in ARMS); r = rates(x[I].sum(1))[3] / rates(b[I].sum(1))[3]; e = float(rates(x.sum(0))[3] / rates(b.sum(0))[3]); q = np.percentile(r, (2.5, 97.5)); J['retained|' + io] = [round(100 * float(y), 1) for y in (e, *q)]; print(io, 'quiet calls: interruptions the gate keeps of those LiveKit keeps', round(e, 3), np.round(q, 3))
    json.dump(J, open(dest, 'w'))
