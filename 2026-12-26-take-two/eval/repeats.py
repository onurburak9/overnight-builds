"""Two real takes by one guitarist: in GuitarSet a player often goes round the same chords twice in one recording. The first time round
is one take, the second the other; three or four such pieces by one player are joined, so a take lasts about a minute.
eval/repeats.py OUT SEED [clean] : NN0.wav, NN1.wav, truth.json. Waits and restarts are cut in as in acoustic.py; clean cuts none.
Played to a click, and with whatever the player changed the second time."""
import sys, os, json, numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from acoustic import *
def chroma(notes, a, beat, n):
    C = np.zeros((n, 12))
    for s, e, p, *_ in notes:
        for k in range(max(0, int((s - a) / beat)), min(n, int((e - a) / beat) + 1)):
            o = min(e, a + (k + 1) * beat) - max(s, a + k * beat)
            if o > 0: C[k, int(p) % 12] += o
    return C / (np.linalg.norm(C, axis=1, keepdims=True) + 1e-9)
def twice(r):
    """the shift in bars at which the chords come round again, and how alike the two rounds are"""
    beat = 60 / float(r['id'].split('_')[1].split('-')[1]); N = r['notes']; best = (0, 0)
    for bars in range(4, 17, 2):
        n = bars * 4
        if 2 * n * beat > r['dur'] + .3 or n * beat < 9: continue
        a, b = chroma(N, 0, beat, n), chroma(N, n * beat, beat, n); s = float(np.mean(np.sum(a * b, 1)))
        if s > best[0] + .02: best = (s, n * beat)
    return best
if __name__ == '__main__':
    out, seed, clean = sys.argv[1], int(sys.argv[2]), 'clean' in sys.argv; os.makedirs(out, exist_ok=True); r = np.random.default_rng(seed); truth = []; pool = {}; seen = []
    for i, x in IDX.items():
        if '_comp_mic' not in i: continue
        s, L = twice(x); seen.append(s)
        if s > .72: pool.setdefault(i[:2], []).append((i, L, s))
    print(len(seen), 'accompaniments;', sum(map(len, pool.values())), 'go round twice; likeness', np.round(np.quantile([s for v in pool.values() for *_, s in v], [0, .5, 1]), 2))
    q = 0
    for pl, v in sorted(pool.items()):
        v = [v[k] for k in r.permutation(len(v))]
        while v:
            g = []; T = 0
            while v and T < 50: g.append(v.pop()); T += g[-1][1]
            if T < 35: break
            takes = []; plan = [[], []] if clean else [['break', 'restart'], ['restart', 'break']]
            for k in (0, 1):
                xs = []; ons = []; t0 = 0
                for i, L, s in g:
                    y = sf.read(f'{G}/{i}.wav')[0]; a = int(k * L * SR); z = y[a:a + int(L * SR)]; z = z / (np.sqrt(np.mean(z ** 2)) + 1e-9) * .1; f = 80; z[:f] *= np.linspace(0, 1, f); z[-f:] *= np.linspace(1, 0, f); xs.append(z)
                    ons += [t0 + n[0] - k * L for n in IDX[i]['notes'] if k * L <= n[0] < (k + 1) * L]; t0 += len(z) / SR
                ons = sorted(ons); y, ev, m = cut(np.concatenate(xs), ons, r, list(r.permutation(plan[k]))); y = y + r.normal(0, .001, len(y)); sf.write(f'{out}/{q:02d}{k}.wav', np.clip(y, -1, 1), SR); takes.append(dict(events=ev, marks=m))
            truth.append(dict(id=q, lens=[round(L, 2) for _, L, _ in g], player=pl, pieces=[i for i, *_ in g], alike=[round(s, 2) for *_, s in g], takes=takes)); q += 1
    json.dump(truth, open(out + '/truth.json', 'w')); print(q, 'pairs', len({t['player'] for t in truth}), 'players')
