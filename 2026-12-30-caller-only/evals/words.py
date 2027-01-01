"""Does cleaning the audio before speech-to-text help? The caller's own utterances, cut from the filtered call by the transcript's times, against the human transcript.
Errors are kept apart: caller words lost, caller words changed, words added (the room's). usage: words.py WORK_DIR MIX_DIR MODELS_DIR OUT.json SPLIT STEP FILTER..."""
import collections, json, os, re, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp
import numpy as np
from lib import turns as T
FIX = {"okay": "ok", "alright": "all right", "mhm": "", "um": "", "uh": "", "hmm": "", "mm": ""}; MAX = 5; D = 'zero one two three four five six seven eight nine'.split()
def norm(t):
    t = re.sub(r'\d', lambda m: ' ' + D[int(m.group())] + ' ', t.lower().replace('-', ' ')); return [w for x in re.findall(r"[a-z']+", t) for w in FIX.get(x, x).split()]
def align(r, h):
    """(lost, changed, added)"""
    n, m = len(r), len(h); c = [[None] * (m + 1) for _ in range(n + 1)]; c[0][0] = (0, 0, 0, 0)
    for i in range(n + 1):
        for j in range(m + 1):
            o = []
            if i: x = c[i - 1][j]; o.append((x[0] + 1, x[1] + 1, x[2], x[3]))
            if j: x = c[i][j - 1]; o.append((x[0] + 1, x[1], x[2], x[3] + 1))
            if i and j: x = c[i - 1][j - 1]; e = r[i - 1] != h[j - 1]; o.append((x[0] + e, x[1], x[2] + e, x[3]))
            if o: c[i][j] = min(o)
    return c[n][m][1:]
def start(m):
    global R; import sherpa_onnx as S; d = f'{m}/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8/'; k = f'{m}/sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06/'
    R = dict(parakeet=S.OfflineRecognizer.from_transducer(encoder=d + 'encoder.int8.onnx', decoder=d + 'decoder.int8.onnx', joiner=d + 'joiner.int8.onnx', tokens=d + 'tokens.txt', num_threads=1, model_type='nemo_transducer'),
             kroko=S.OnlineRecognizer.from_transducer(encoder=k + 'encoder.onnx', decoder=k + 'decoder.onnx', joiner=k + 'joiner.onnx', tokens=k + 'tokens.txt', num_threads=1))
def write(n, y):
    y = np.concatenate([np.zeros(4000, np.float32), y.astype(np.float32) / 32768, np.zeros(12000, np.float32)]); r = R[n]; q = r.create_stream(); q.accept_waveform(16000, y)
    if n == 'parakeet': r.decode_stream(q); return q.result.text
    q.input_finished()
    while r.is_ready(q): r.decode_stream(q)
    return r.get_result(q)
def one(a):
    s, w, d, name = a; from evals.hear import through
    U = [t for t in T.load_words(f"{w}/data/transcript/{s['sid']}.json")['caller'] if len(norm(' '.join(t['w']))) >= 3][:MAX]
    x = through(np.load(f"{d}/{s['id']}.npz")['mix'], name); sh = s['dur'] - json.load(open(f"{w}/data/len.json"))[s['sid']]; out = []
    for t in U:
        r = norm(' '.join(t['w'])); a_, b = t['a'] + max(0, sh), t['b'] + max(0, sh)
        if len(r) < 2 or 'unk' in t['w'] or b - a_ > 15 or any(u['a'] < b and u['b'] > a_ for u in s['put']): continue
        y = x[max(0, int((a_ - .2) * 16000)):int((b + .3) * 16000)]
        for n in R: h = write(n, y); out.append(dict(id=s['id'], who=s['who'], kind=s['kind'], down=s['down'], f=name, stt=n, n=len(r), e=align(r, norm(h)), a=round(a_, 2), ref=' '.join(r), hyp=h))
    return out
if __name__ == '__main__':
    w, d, m, dest, sp, step = sys.argv[1:7]; import soundfile as sf
    if not os.path.exists(f'{w}/data/len.json'): json.dump({f[:-4]: sf.info(f'{w}/audio/caller/{f}').duration for f in os.listdir(f'{w}/audio/caller')}, open(f'{w}/data/len.json', 'w'))
    S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] in sp.split(',')][::1]; S = [s for i, s in enumerate(S) if (i // 4) % int(step) == 0]
    with mp.get_context('spawn').Pool(4, start, (m,)) as p: O = [o for r in p.imap_unordered(one, [(s, w, d, n) for s in S for n in sys.argv[7:]]) for o in r]
    json.dump(O, open(dest, 'w')); print(len(S), 'scenes')
    for stt in ('parakeet', 'kroko'):
        for kind, L in (('clean', None), ('noise', None), ('person', None), ('tv', (0, 6)), ('tv', (12, 18, 24))):
            for f in sys.argv[7:]:
                o = [x for x in O if x['stt'] == stt and x['kind'] == kind and x['f'] == f and (L is None or x['down'] in L)]; n = sum(x['n'] for x in o)
                if n: q = [100 * sum(x['e'][i] for x in o) / n for i in range(3)]; print(f'{stt:9}{kind:7}{str(L or ""):13}{f:9} words {n:4}  errors {sum(q):5.1f}  lost {q[0]:4.1f} changed {q[1]:4.1f} added {q[2]:4.1f}')
