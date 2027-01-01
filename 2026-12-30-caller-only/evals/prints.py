"""Can a voice print tell the caller from the room in under two seconds of phone audio? Windows inside the agent's sentences: during a real interruption
(from its start) against background alone. The print to compare with is learned from the mixed audio before that sentence, from the loudest voice heard while the agent was quiet.
IDEAL=1 learns the print from the clean channel, to see the ceiling. usage: prints.py MIX_DIR HEAR_DIR MODEL.onnx OUT.json [split]"""
import json, os, sys, time; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp
import numpy as np
from evals.gate import agent_on, loud, F
IDEAL = os.environ.get('IDEAL') == '1'      # print learned from the caller's clean channel: a ceiling, not something a call can have
def start(m):
    global X; import sherpa_onnx as S; X = S.SpeakerEmbeddingExtractor(S.SpeakerEmbeddingExtractorConfig(model=m, num_threads=1))
def emb(x):
    q = X.create_stream(); q.accept_waveform(16000, (x / 32768).astype(np.float32)); q.input_finished(); e = np.array(X.compute(q)); return e / (np.linalg.norm(e) + 1e-9)
def one(a):
    s, d, v = a; z = np.load(f"{d}/{s['id']}.npz"); x = z['mix']; p = np.load(f"{v}/off-mix/{s['id']}.npy"); db = loud(x); busy = agent_on(s, len(p)); out = []; T = time.time(); c = 0
    for a_, b in s['talk']:
        i = int(a_ / F); k = np.where((p[:i] >= .5) & ~busy[:i])[0]
        if len(k) < 30: continue
        ref = np.sort(db[k])[-30]; k = k[db[k] > ref - 12][-300:]                            # up to 10 s of the loudest voice
        if len(k) < 60: continue
        if IDEAL: k = np.where((loud(z['clean']) > loud(z['bed']) + 0) & (loud(z['clean']) > 45))[0][-300:]; src = z['clean']
        else: src = x
        if len(k) < 60: continue
        E = emb(np.concatenate([src[j * 512:(j + 1) * 512] for j in k])); u = [u for u in s['put'] if a_ <= u['a'] < b]
        for w in (.5, .8, 1.2, 1.6):
            if u and u[0]['b'] - u[0]['a'] >= w * .8: t = u[0]['a']; y = 1
            elif not u:
                j = np.where(p[i:int(b / F)] >= .5)[0]
                if not len(j): continue
                t = a_ + j[0] * F; y = 0
                if t + w > b: continue
            else: continue
            g = x[int(t * 16000):int((t + w) * 16000)]; c += 1; out.append(dict(id=s['id'], who=s['who'], kind=s['kind'], down=s['down'], w=w, y=y, sim=float(emb(g) @ E), lv=float(loud(g).max() - ref), heard=len(k) * F))
    return out, time.time() - T, c
def eer(P, N):
    q = np.sort(np.concatenate([P, N])); return min((max(np.mean(P < t), np.mean(N >= t)) for t in q), default=1)
if __name__ == '__main__':
    d, v, m, dest = sys.argv[1:5]; sp = sys.argv[5] if len(sys.argv) > 5 else 'tune'; S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] in sp.split(',') and s['kind'] in ('tv', 'person')]
    with mp.get_context('spawn').Pool(4, start, (m,)) as p: R = p.map(one, [(s, d, v) for s in S], chunksize=4)
    O = [o for r, _, _ in R for o in r]; json.dump(O, open(dest, 'w')); print(os.path.basename(m), 'ms per print', round(1000 * sum(t for _, t, _ in R) / sum(c for *_, c in R)))
    for w in (.5, .8, 1.2, 1.6):
        for lab, L in (('0-6', (0, 6)), ('12-24', (12, 18, 24))):
            P, N = [np.array([o['sim'] for o in O if o['w'] == w and o['y'] == y and o['down'] in L]) for y in (1, 0)]
            if len(P) and len(N): print(f'  {w}s {lab:6} n {len(P)}/{len(N)}  equal error {100 * eer(P, N):.0f}%  medians {np.median(P):.2f} {np.median(N):.2f}')
