"""Separate real performances of one piece (from maestro.py) with holds and restarts cut in. eval/separate.py RAW OUT SEED [which pieces, 0-based, as a,b,c]"""
import sys, os, json, numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from acoustic import cut, SR
raw, out, seed = sys.argv[1:4]; os.makedirs(out, exist_ok=True); r = np.random.default_rng(int(seed)); T = []; pick = [int(x) for x in sys.argv[4].split(',')] if len(sys.argv) > 4 else None
for q in json.load(open(raw + '/index.json')):
    if pick and q['id'] not in pick: continue
    takes = []; i = len(T)
    for k in range(q['n']):
        f = f'{raw}/{q["id"]:02d}{k}'; y = sf.read(f + '.wav')[0]; o = json.load(open(f + '.json')); ons = [u for j, u in enumerate(o) if not j or u - o[j - 1] > .06]
        s = max(0, ons[0] - .5); y = y[int(s * SR):]; ons = [u - s for u in ons if u - s < len(y) / SR - 1]; y = y / (np.percentile(np.abs(y), 99.5) + 1e-9) * .5
        y, ev, m = cut(y, ons, r, [str(w) for w in r.choice(['break', 'restart'], int(r.integers(1, 3)))]); sf.write(f'{out}/{i:02d}{k}.wav', np.clip(y, -1, 1), SR); takes.append(dict(events=ev, marks=m, dur=len(y) / SR))
    T.append(dict(id=i, piece=q['piece'], common=None, takes=takes))
json.dump(T, open(out + '/truth.json', 'w')); print(out, len(T))
