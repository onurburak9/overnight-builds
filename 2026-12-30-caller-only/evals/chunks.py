"""Voice prints of every full second of every scene, once, so that ways of learning the caller can be compared cheaply. usage: chunks.py MIX_DIR MODEL.onnx OUT.npz SPLITS [KINDS]"""
import json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np
from evals.prints import start, emb
import evals.prints as P
def one(a):
    d, i = a; x = np.load(f'{d}/{i}.npz')['mix']; return i, np.stack([emb(x[k:k + 16000]) for k in range(0, len(x) - 15999, 16000)]).astype(np.float16)
if __name__ == '__main__':
    d, m, out, sp = sys.argv[1:5]; K = (sys.argv[5] if len(sys.argv) > 5 else 'tv,person').split(','); S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] in sp.split(',') and s['kind'] in K]
    with mp.get_context('spawn').Pool(4, start, (m,)) as p: np.savez(out, **dict(p.imap_unordered(one, [(d, s['id']) for s in S])))
