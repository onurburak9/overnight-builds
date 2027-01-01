"""Level gate: only a voice about as loud as this caller may count. The caller's level is learned from the mixed audio itself, while the agent is quiet.
usage: gate.py MIX_DIR HEAR_DIR [split]"""
import json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np
from evals.stops import fires, total, F
def loud(x):
    n = len(x) // 512; y = x[:n * 512].astype(np.float32).reshape(n, 512); return 10 * np.log10(np.mean(y ** 2, 1) + 1)
def agent_on(s, n):
    """Frames in which the agent speaks (all we know is its own sentences; the shorter ones are not listed, so they count as quiet)."""
    m = np.zeros(n, bool)
    for a, b in s['talk']: m[int(a / F):int(b / F) + 1] = True
    return m
def gated(p, db, busy, margin, hold=5, top=30, need=30):
    """p with every frame zeroed whose loudest of the last `hold` frames is more than `margin` dB under the caller's level: the `top`-th loudest voiced frame
    heard so far while the agent was quiet (so about one second of the loudest voice). Until `need` such frames are in, nothing is held back."""
    import heapq
    out = p.copy(); best = []; n = 0
    for i in range(len(p)):
        if n >= need and db[max(0, i - hold + 1):i + 1].max() < best[0] - margin: out[i] = 0
        if not busy[i] and p[i] >= .5:
            n += 1; (heapq.heappush if len(best) < top else heapq.heappushpop)(best, db[i])
    return out
def heard_from(s, need=1.0):
    """When the caller has spoken for `need` seconds in all; before that no lock can know them."""
    t = 0
    for a, b in s['caller']:
        if t + b - a >= need: return a + need - t
        t += b - a
    return 1e9
if __name__ == '__main__':
    d, v = sys.argv[1:3]; sp = sys.argv[3] if len(sys.argv) > 3 else 'tune'; S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] == sp]
    D = {}; 
    for s in S:
        z = np.load(f"{d}/{s['id']}.npz"); p = np.load(f"{v}/off-mix/{s['id']}.npy"); D[s['id']] = p, loud(z['mix']), agent_on(s, len(p))
        if s['id'].endswith('tv') and len(D) < 90: print(s['down'], 'caller', round(np.percentile(loud(z['clean']), 90), 1), 'bed', round(np.percentile(loud(z['bed']), 90), 1), end=' | ')
    print()
    for s in S: k = heard_from(s); s['talk'] = [t for t in s['talk'] if t[0] > k]
    for m in (None, 18, 15, 12, 10, 8, 6):
        R = {}
        for s in S: p, db, busy = D[s['id']]; R[s['id']] = [t for t, *_ in fires(p if m is None else gated(p, db, busy, m))]
        print('margin', m)
        for kind in ('clean', 'tv', 'person', 'noise'):
            X = [s for s in S if s['kind'] == kind]; r = total(X, lambda s: R[s['id']]); lv = [total([s for s in X if s['down'] == l], lambda s: R[s['id']]) for l in (0, 6, 12, 18, 24)]
            print(f"  {kind:7} false {r['false']:5.1f} kept {r['kept']:5.1f} missed {r['missed']:4.1f} delay {r['delay']:.2f} | false by level", [round(x['false']) for x in lv], 'kept', [round(x['kept']) for x in lv])
