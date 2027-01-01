"""Can the room's words be taken out one by one, by when each was spoken? A recogniser that gives each word a time (`SpeechData.words`) lets a word be dropped when nothing over the bar was heard at that moment,
without silencing any sound. Same calls and same counting as own_turn.py. usage: single_words.py MIX_DIR HEAR_DIR SPLIT PER_KIND slack:back:on[,...]  (dB under the bar that still count; seconds looked at before and after the word's time)"""
import json, os, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np
from calleronly.gate import Bar
from evals.sim import load, sim
from evals.ears import model
from evals.own_turn import bag
def write(x):
    """[(word, seconds from the start)]: a word's time is that of its first piece."""
    r = model(); q = r.create_stream(); out = []; off = 0.; step = 1600
    def take(t0):
        for tok, t in zip(r.tokens(q), r.timestamps(q)):
            new = tok[:1] in ' \u2581'
            if new or not out or out[-1][2] != t0: out.append([tok.strip(' \u2581'), t0 + t, t0])
            else: out[-1][0] += tok
    for i in range(0, len(x), step):
        q.accept_waveform(16000, x[i:i + step].astype(np.float32) / 32768)
        while r.is_ready(q): r.decode_stream(q)
        if r.is_endpoint(q): take(off + r.start_time(q)); r.reset(q)
    q.accept_waveform(16000, np.zeros(8000, np.float32))
    while r.is_ready(q): r.decode_stream(q)
    take(off + r.start_time(q)); return [(w, t) for w, t, _ in out if w]
def one(a):
    s, d, v, V = a; z = np.load(f"{d}/{s['id']}.npz"); p, db = load(s, d, v); _, tr = sim(s, p, db, {}, 0., greet=1, back=1., trace=True); n = len(tr); own = np.array([t[0] in ('listening', 'waiting', 'thinking') for t in tr]); cut = lambda x: x[:n * 512].reshape(n, 512).copy(); m, c = cut(z['mix']), cut(z['clean']); m[~own] = 0; c[~own] = 0; ref = bag(' '.join(w for w, _ in write(c.reshape(-1)))); out = {}; b = Bar(); L = []
    for i in range(n): b.step(float(db[i]), tr[i][0], p[i] >= .5); l = b.level('listening'); L.append(-1e9 if l is None else l)
    W = write(m.reshape(-1)); L, D = np.array(L), np.asarray(db[:n], float)
    for name in V:
        sl, back, on = (1e9, 0, .03) if name == 'raw' else (float(q) for q in name.split(':')); keep = []
        for w, t in W:
            i, j = max(0, int((t - back) / .032)), min(n, int((t + on) / .032) + 1)
            if i >= n or (D[i:j] >= L[i:j] - sl).any(): keep.append(w)
        h = bag(' '.join(keep)); out[name] = (sum((h - ref).values()), sum((ref - h).values()), sum(ref.values()))
    return s['kind'], s['down'], out
if __name__ == '__main__':
    d, v, sp, n, V = sys.argv[1:6]; V = V.split(','); S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] in sp.split('+') and s['talk'] and s['dur'] < 90]
    S = [s for k in ('tv', 'person', 'noise', 'clean') for s in [s for s in S if s['kind'] == k][:int(n)]]
    with mp.get_context('spawn').Pool(int(os.environ.get('POOL', 4))) as p: R = p.map(one, [(s, d, v, V) for s in S], chunksize=2)
    print(f'{sp}: words of 100 the caller said: + the room\'s written down as theirs, - theirs lost')
    for name in V:
        f = lambda q: '+%3.0f -%3.0f' % tuple(100 * sum(r[2][name][i] for r in q) / max(1, sum(r[2][name][2] for r in q)) for i in (0, 1)); print(f'{name:14}', ' | '.join(f"{k} {f([r for r in R if r[0] == k])}" for k in ('tv', 'person', 'noise', 'clean')), '| tv 6 dB and more under the caller', f([r for r in R if r[0] == 'tv' and r[1] >= 6]))
