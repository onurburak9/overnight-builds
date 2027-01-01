"""Lost turns: does the recogniser write down the ROOM's words while the agent speaks and the caller is silent? LiveKit takes any finished line as the caller's turn.
Raw audio (what LiveKit sends) against `hush`. Also the other side: of the words it hears when the caller really speaks over the agent, how many survive `hush`.
usage: lost.py MIX_DIR HEAR_DIR MODELS_DIR SPLIT OUT.json in|out PER_KIND"""
import json, os, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np
from evals.sim import load, sim
from evals import words as W
STT = [x for x in os.environ.get('STT', '').split(',') if x]
MUCH = [int(m) for m in os.environ.get('MUCH', '4').split(',')]
def hushed(x, tr, much=4, keep=37):
    """What LoudVAD.hush lets through (keep: 1.2 s; much: steps over the bar in those 1.2 s that count as a caller even if the agent wasn't stopped)."""
    st = [a for a, *_ in tr]; n = len(st); k = np.array([a != 'speaking' for a in st]); o = np.array([z for *_, z in tr], int)
    for i in range(1, n):
        if st[i] != 'speaking' and st[i - 1] == 'speaking':
            for q in range(i - 1, max(-1, i - 1 - keep), -1):
                if st[q] != 'speaking': break
                k[q] = st[i] == 'paused' or tr[q][1]
    let = False
    for i in range(n):
        let = st[i] == 'speaking' and (o[i:i + keep + 1].sum() >= much or let and tr[i][1]); k[i] |= let
    y = x[:n * 512].copy().reshape(n, 512); y[~k] = 0; return y.reshape(-1)
def one(a):
    s, d, v, io = a; x = np.load(f"{d}/{s['id']}.npz")['mix']; p, db = load(s, d, v); _, tr = sim(s, p, db, {}, 3. if io == 'in' else 0., greet=1, back=1., trace=True); A = dict(raw=x.copy(), **{f'm{m}': hushed(x, tr, m) for m in MUCH}); out = []
    if io == 'in' and s['talk']:
        t = int(s['talk'][0][0] * 16000)
        for y in A.values(): y[t:t + 48000] = 0          # LiveKit's warm-up: the recogniser gets silence for the first 3 s
    for a_, b in s['talk']:
        u = [u for u in s['put'] if a_ <= u['a'] < b]; i, j = (int(a_ * 16000), int(b * 16000)) if not u else (int((u[0]['a'] - .2) * 16000), int((u[0]['b'] + .3) * 16000))
        seen = {}
        for k, y in A.items():
            for m in STT or W.R: h = m, y[i:j].tobytes(); t = seen[h] if h in seen else W.norm(W.write(m, y[i:j])) if y[i:j].any() else []; seen[h] = t; out.append(dict(id=s['id'], who=s['who'], kind=s['kind'], down=s['down'], free=not u, f=k, stt=m, words=len(t), text=' '.join(t)))
    return out
if __name__ == '__main__':
    d, v, m, sp, dest, io, n = sys.argv[1:8]; S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] == sp and s['talk']]
    S = [s for k in ('tv', 'person', 'noise', 'clean') for s in [s for s in S if s['kind'] == k][::1][:int(n)]]
    with mp.get_context('spawn').Pool(4, W.start, (m,)) as p: O = [o for r in p.imap_unordered(one, [(s, d, v, io) for s in S]) for o in r]
    json.dump(O, open(dest, 'w'))
    print(sp, io, 'outbound' if io == 'out' else 'inbound', "| free: sentences in which the room's words were written down, of those the caller left alone; caller: interruptions in which any word was heard; %")
    for stt in STT or ('parakeet', 'kroko'):
        for k in ('tv', 'person', 'noise', 'clean'):
            m = lambda f, free: '%3.0f' % (100 * np.mean([o['words'] > 0 for o in O if o['stt'] == stt and o['kind'] == k and o['f'] == f and o['free'] == free] or [0])); c = [sum(o['free'] == b and o['stt'] == stt and o['kind'] == k and o['f'] == 'raw' for o in O) for b in (1, 0)]
            print(f"{stt:9}{k:7} n {c[0]}/{c[1]}", ' | '.join(f"{f} free {m(f, True)} caller {m(f, False)}" for f in ['raw'] + [f'm{x}' for x in MUCH]))
