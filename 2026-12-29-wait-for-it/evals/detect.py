"""Every detector on every pause. usage: detect.py WORK_DIR TURNS.json OUT.json
lk: LiveKit's bundled turn detector (livekit-local-inference), fed as _LocalTransport feeds it.
st: Pipecat's smart-turn v3.2 (bundled ONNX), same pauses.
For each segment j of a turn and each start i<=j: the probability when the turn is counted from segment i
(a reply that was dropped resets LiveKit's turn, so later pauses can be counted from a later start)."""
import json, os, sys, collections
from multiprocessing import Pool
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from evals.vad_all import to16k
SR, HEAR = 16000, 0.27                # silence in the audio when LiveKit asks for the prediction (measured live: 0.26 to 0.28)
PADS = (0.49, 0.25, 0.05)             # audio before the first word: PREFIX_PADDING 0.5 less one frame, or less when a reply was started just before it (that empties the buffer)
ST_HEAR = 0.224
_e = _s = None
def lk(y, onset, end, pad=PADS[0]):
    from livekit.local_inference import EOT, EOT_MAX_SAMPLES
    global _e
    _e = _e or EOT()
    b = int((end + HEAR) * SR); a = max(0, int((onset - pad) * SR))
    return float(_e.predict(np.ascontiguousarray(y[max(a, b - EOT_MAX_SAMPLES):b]), turn_samples=b - a))
def st(y, onset, end):
    global _s
    import onnxruntime as ort
    from evals._whisper_features import compute_whisper_log_mel_features as mel
    if _s is None:
        o = ort.SessionOptions(); o.intra_op_num_threads = o.inter_op_num_threads = 1
        _s = ort.InferenceSession(os.environ['SMART_TURN'], sess_options=o)
    x = y[max(0, int((onset - 0.5) * SR)):int((end + ST_HEAR) * SR)].astype(np.float32) / 32768
    x = x[-8 * SR:]; x = np.pad(x, (8 * SR - len(x), 0))
    return float(_s.run(None, {'input_features': mel(x, do_normalize=True)[None]})[0][0].item())
def one(a):
    w, sid, ts = a
    x, sr = sf.read(f'{w}/audio/caller/{sid}.wav', dtype='int16'); y = to16k(x, sr); out = []
    for k, segs, sh in ts:
        P = {}
        for j, s in enumerate(segs):
            for i in range(j + 1):
                if j - i > 2 and i: continue
                a, b = segs[i][0] - sh, s[1] - sh; P[f'{i},{j}'] = lk(y, a, b)
                if i and b + HEAR - a < 2: P[f'{i},{j}'] = [P[f'{i},{j}'], *(lk(y, a, b, q) for q in PADS[1:])]      # longer than the 2 s it hears: no difference
        out.append((f'{sid}:{k}', dict(lk=P, st=[st(y, segs[0][0] - sh, s[1] - sh) for s in segs])))
    return out
if __name__ == '__main__':
    w, tf, of = sys.argv[1:4]; by = collections.defaultdict(list)
    for t in json.load(open(tf)): by[t['sid']].append((t['k'], [(s['a'], s['b']) for s in t['segs']], t['shift']))
    jobs = [(w, s, v) for s, v in by.items()]
    if len(sys.argv) > 4: jobs = jobs[:int(sys.argv[4])]
    R = {}
    with Pool(4) as p:
        for i, r in enumerate(p.imap_unordered(one, jobs, 4)):
            R.update(r)
            if i % 100 == 0: print(i, flush=True); json.dump(R, open(of, 'w'))
    json.dump(R, open(of, 'w')); print('done', len(R))
