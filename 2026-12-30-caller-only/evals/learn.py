"""Ways to learn who the caller is from a call with a TV in it. The idea tried here: while the AGENT speaks, whatever voice is on the line is the room.
Prints of whole seconds (chunks.py), each judged only with what was heard before that sentence. usage: learn.py MIX_DIR HEAR_DIR CHUNKS.npz [MIN_HEARD_S]"""
import json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np
from evals.gate import agent_on, loud, F
from evals.prints import eer
def unit(v): return v / (np.linalg.norm(v) + 1e-9)
def rows(d, v, C, need=3):
    out = []
    for s in json.load(open(f'{d}/scenes.json')):
        if s['id'] not in C: continue
        E = C[s['id']].astype(np.float32); n = len(E); p = np.load(f"{v}/off-mix/{s['id']}.npy"); x = np.load(f"{d}/{s['id']}.npz")['mix']; db = loud(x); busy = agent_on(s, len(p))
        voiced = np.array([np.mean(p[int(k / F):int((k + 1) / F)] >= .5) for k in range(n)]) >= .6; on = np.array([busy[int(k / F):int((k + 1) / F)].mean() for k in range(n)]); lv = np.array([np.sort(db[int(k / F):int((k + 1) / F)])[-5] for k in range(n)])
        for a, b in s['talk']:
            past = np.arange(n) < int(a); u = [u for u in s['put'] if a <= u['a'] < b]; q = np.where(past & voiced & (on < .1))[0]; r = np.where(past & voiced & (on > .9))[0]
            if len(q) < need: continue
            top = q[lv[q] >= np.sort(lv[q])[-min(10, len(q))]]; A = unit(E[top].mean(0)); ref = np.median(np.sort(lv[q])[-3:])
            if len(r) >= 2:
                R = unit(E[r].mean(0)); far = E[q] @ R - (lv[q] - lv[r].mean()) / 40; k = q[np.argsort(far)[:max(3, len(q) // 3)]]; B = unit(E[k].mean(0))
                for _ in range(3): g = E[q] @ B - E[q] @ R; k = q[g > 0] if (g > 0).sum() >= 2 else k; B = unit(E[k].mean(0))
            else: R = None
            for c in range(int(a), int(b)):
                if c < a or c + 1 > b or not voiced[c]: continue
                over = max([min(c + 1, w['b']) - max(c, w['a']) for w in u] + [0]); y = 1 if over > .6 else 0 if over <= 0 else None
                if y is None: continue
                out.append(dict(down=s['down'], kind=s['kind'], y=y, room=len(r), level=lv[c] - ref, print=E[c] @ A, unlike=-(E[c] @ R) if R is not None else np.nan, both=E[c] @ B - E[c] @ R if R is not None else np.nan, lvroom=lv[c] - lv[r].mean() if R is not None else np.nan))
    return out
if __name__ == '__main__':
    d, v, c = sys.argv[1:4]; O = [o for o in rows(d, v, np.load(c)) if o['room'] >= 2]
    for L in ((0, 6), (12, 18, 24)):
        for k in ('tv', 'person', None):
            o = [x for x in O if x['down'] in L and (k is None or x['kind'] == k)]; P = [x for x in o if x['y']]; N = [x for x in o if not x['y']]
            if len(P) < 5: continue
            f = lambda g: round(100 * eer(np.array([g(x) for x in P]), np.array([g(x) for x in N])))
            print(L, k or 'all', len(P), len(N), {m: f(lambda x: x[m]) for m in ('level', 'lvroom', 'print', 'unlike', 'both')}, 'both+lvroom', f(lambda x: x['both'] + x['lvroom'] / 30))
