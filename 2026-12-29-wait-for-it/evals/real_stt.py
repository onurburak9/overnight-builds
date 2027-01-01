"""Real speech recognisers on the answers to address and phone questions, as a call would get them: what text is there at what moment.
Needs sherpa-onnx and its models (setup_stt.sh). usage: real_stt.py WORK_DIR MODELS_DIR nemotron|kroko|parakeet|parakeet-grow OUT.json [N]
nemotron, kroko: streaming, fed 0.1 s at a time; parakeet: hears each stretch of speech once it is over, as LiveKit's StreamAdapter does it;
parakeet-grow: the same model, given at each pause everything since the answer began, so its last line is the whole answer in one piece.
Times are the seconds of audio heard, so they hold the model's own look-ahead but no network or computing time."""
import json, os, sys, multiprocessing as mp; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, soundfile as sf
KINDS = ('address', 'phone number'); R = None
def make(m, name):
    import sherpa_onnx as S
    if name.startswith('parakeet'):
        d = f'{m}/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8/'; return S.OfflineRecognizer.from_transducer(encoder=d + 'encoder.int8.onnx', decoder=d + 'decoder.int8.onnx', joiner=d + 'joiner.int8.onnx', tokens=d + 'tokens.txt', num_threads=1, model_type='nemo_transducer')
    d, q = (f'{m}/sherpa-onnx-nemotron-speech-streaming-en-0.6b-int8-2026-01-14/', '.int8') if name == 'nemotron' else (f'{m}/sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06/', '')
    return S.OnlineRecognizer.from_transducer(encoder=d + f'encoder{q}.onnx', decoder=d + f'decoder{q}.onnx', joiner=d + f'joiner{q}.onnx', tokens=d + 'tokens.txt', num_threads=1)
def start(m, name): global R, NAME; R, NAME = make(m, name), name
def audio(w, t, a, b):
    """The caller's side between two moments on the shared clock."""
    y, sr = sf.read(f"{w}/audio/caller/{t['sid']}.wav", dtype='float32'); y = np.concatenate([np.zeros(int(t['shift'] * sr), np.float32), y, np.zeros(sr * 5, np.float32)]); return y[max(0, int(a * sr)):int(b * sr)], sr
def one(arg):
    w, t = arg; a = max(0, t['segs'][0]['a'] - .5); end = min(t['agent_next'], t['segs'][-1]['b'] + 4); out = []
    if NAME == 'parakeet':
        for s in t['segs']:
            y, sr = audio(w, t, max(0, s['a'] - .3), s['b'] + .25); z = np.zeros(sr // 3, np.float32); q = R.create_stream(); q.accept_waveform(sr, np.concatenate([z, y, z])); R.decode_stream(q)
            if q.result.text.strip(): out.append((round(s['b'] + .25, 3), q.result.text.strip()))      # one entry a stretch, not cumulative
        return f"{t['sid']}:{t['k']}", out
    if NAME == 'parakeet-grow':
        for s in t['segs']:
            y, sr = audio(w, t, max(0, t['segs'][0]['a'] - .3), s['b'] + .25); z = np.zeros(sr // 3, np.float32); q = R.create_stream(); q.accept_waveform(sr, np.concatenate([z, y, z])); R.decode_stream(q); out.append((round(s['b'] + .25, 3), q.result.text.strip()))
        return f"{t['sid']}:{t['k']}", out
    y, sr = audio(w, t, a, end); y = np.concatenate([y, np.zeros(int(sr * max(0, t['segs'][-1]['b'] + 4 - end)), np.float32)]); q = R.create_stream(); n = sr // 10; was = ''      # silence once the other side speaks
    for i in range(0, len(y), n):
        q.accept_waveform(sr, y[i:i + n])
        while R.is_ready(q): R.decode_stream(q)
        x = R.get_result(q).strip()
        if x != was: out.append((round(a + min(i + n, len(y)) / sr, 3), x)); was = x
    return f"{t['sid']}:{t['k']}", out
if __name__ == '__main__':
    w, m, name, dest = sys.argv[1:5]; T = [t for t in json.load(open(f'{w}/turns.json')) if t['kind'] in KINDS]
    if len(sys.argv) > 5: T = T[::len(T) // int(sys.argv[5])]
    with mp.Pool(os.cpu_count(), start, (m, name)) as p: O = dict(p.imap_unordered(one, [(w, t) for t in T], 4))
    json.dump(O, open(dest, 'w'), separators=(',', ':')); print(len(O), 'answers,', sum(not v for v in O.values()), 'with no words')
