"""Speech-to-text in the caller's own turn: does silencing what is under the bar there keep the room's words out, and how many of the caller's does it cost? The whole call goes through a streaming recogniser once a variant,
silent while the agent is heard; the words are held against what it writes for the same moments without the room. usage: own_turn.py MIX_DIR HEAR_DIR SPLIT PER_KIND slack:hold:before:open[,...]  ('raw' = untouched)"""
import json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np, re, collections
from calleronly.gate import Bar
from evals.sim import load, sim
from evals.ears import model
bag = lambda t: collections.Counter(re.findall(r"[a-z']+", t.lower()))
def write(parts):
    r = model(); q = r.create_stream(); out = []
    for x in parts:
        q.accept_waveform(16000, x.astype(np.float32) / 32768)
        while r.is_ready(q): r.decode_stream(q)
        if r.is_endpoint(q): out.append(r.get_result(q).strip()); r.reset(q)
    q.accept_waveform(16000, np.zeros(8000, np.float32))
    while r.is_ready(q): r.decode_stream(q)
    return ' '.join(out + [r.get_result(q).strip()])
def one(a):
    s, d, v, V = a; z = np.load(f"{d}/{s['id']}.npz"); p, db = load(s, d, v); _, tr = sim(s, p, db, {}, 0., greet=1, back=1., trace=True); n = len(tr); own = np.array([t[0] in ('listening', 'waiting', 'thinking') for t in tr]); cut = lambda x: x[:n * 512].reshape(n, 512).copy(); m, c = cut(z['mix']), cut(z['clean']); m[~own] = 0; c[~own] = 0; ref = bag(write(c)); out = {}
    for name in V:
        if name == 'raw': y = list(m)
        else:
            sl, hold, bef, op = (float(q) for q in name.split(':')); b = Bar(open_after=op, hold_turn=22); y = []; last = collections.deque(maxlen=int(hold)); pre = collections.deque(maxlen=int(bef / .032))
            for i in range(n):
                b.step(float(db[i]), tr[i][0], p[i] >= .5)
                if not own[i]: y.append(m[i]); last.clear(); pre.clear(); continue
                last.append(float(db[i])); l = b.level('listening')
                if l is not None and max(last) < l - sl: pre.append(m[i]); y.append(np.zeros(512, np.int16))
                else: y += list(pre) + [m[i]]; pre.clear()
        h = bag(write(y)); out[name] = (sum((h - ref).values()), sum((ref - h).values()), sum(ref.values()))
    return s['kind'], s['down'], out
if __name__ == '__main__':
    d, v, sp, n, V = sys.argv[1:6]; V = V.split(','); S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] in sp.split('+') and s['talk'] and s['dur'] < 90]
    S = [s for k in ('tv', 'person', 'noise', 'clean') for s in [s for s in S if s['kind'] == k][:int(n)]]
    with mp.get_context('spawn').Pool(4) as p: R = p.map(one, [(s, d, v, V) for s in S], chunksize=2)
    print(f'{sp}: words of 100 the caller said: + the room\'s written down as theirs, - theirs lost')
    for name in V:
        f = lambda q: '+%3.0f -%3.0f' % tuple(100 * sum(r[2][name][i] for r in q) / max(1, sum(r[2][name][2] for r in q)) for i in (0, 1)); print(f'{name:18}', ' | '.join(f"{k} {f([r for r in R if r[0] == k])}" for k in ('tv', 'person', 'noise', 'clean')), '| tv 6 dB and more under the caller', f([r for r in R if r[0] == 'tv' and r[1] >= 6]))
