"""turns.json for the page. usage: export.py WORK_DIR"""
import json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.score import load
from evals.simple import state
T, P = load(sys.argv[1]); out = []; rd = lambda v: [round(x, 4) for x in v] if isinstance(v, list) else round(v, 4)
for t in T:
    z = t['segs'][0]['a']; q = P[t['id']]; S = []
    for j, s in enumerate(t['segs']):
        r = [round(s['a'] - z, 3), round(s['b'] - z, 3), int(bool(s['w'])), round(q['st'][j], 3), rd(q['lk'][f'0,{j}'])]
        S.append(r + [rd(q['lk'][f'{i},{j}']) for i in (j, j-1, j-2) if i > 0])
    o = dict(k=t['kind'], s=S)
    if t['kind'] in ('address', 'phone number'): o['h'] = ''.join(state(t, j)[0] for j in range(len(S)))       # at each pause: n no digit yet, h some of the number, c all of it
    out.append(o)
open('page/turns.json', 'w').write('[\n' + ',\n'.join(json.dumps(o, separators=(',', ':')) for o in out) + '\n]'); print(len(out))
