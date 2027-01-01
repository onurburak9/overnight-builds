"""Real calls with a room behind the caller. For each call: the caller's channel, some of the caller's own utterances from OTHER calls laid over the
agent's sentences (the real interruptions), and one background running from the first second to the last at a constant level.
usage: mix.py WORK_DIR NOISE_DIR OUT_DIR [CALLS_PER_CALLER]"""
import collections, glob, hashlib, json, os, random, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp
import numpy as np, soundfile as sf
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt
from lib import turns as T
SR = 16000; LEVELS = (0, 6, 12, 18, 24); SPLITS = ('tune', 'choose', 'test')
def vad(x):
    from livekit.local_inference import VAD
    v = VAD(); return np.array([v.predict(x[i:i + 512]) for i in range(0, len(x) - 511, 512)], np.float32)
def load(p):
    x, sr = sf.read(p, dtype='float32'); x = x if x.ndim == 1 else x[:, 0]; return resample_poly(x, SR // 8000, 1) if sr == 8000 else x if sr == SR else resample_poly(x, SR, sr)
def pcm(x): return (np.clip(x, -1, 1) * 32767).astype(np.int16)
def active(x, segs): 
    m = np.zeros(len(x), bool)
    for a, b in segs: m[int(a * SR):int(b * SR)] = True
    return np.sqrt(np.mean(x[m] ** 2)) if m.any() else 0
def room(r):
    """A made-up room: direct sound, then a tail that dies away in 0.25 to 0.6 s, highs first."""
    t60 = r.uniform(.25, .6); n = int(t60 * SR); g = np.random.default_rng(r.randrange(1 << 30)); h = g.standard_normal(n) * 10 ** (-3 * np.arange(n) / n); h = sosfilt(butter(1, 3500, fs=SR, output='sos'), h)
    h *= r.uniform(.5, 1.2) / np.sqrt(np.sum(h ** 2)); h[0] += 1; return h.astype(np.float32)
def phone(x):
    """What the phone network does: narrow band, 8 kHz, G.711 mu-law."""
    y = resample_poly(sosfilt(butter(4, [250, 3400], 'band', fs=SR, output='sos'), x), 1, 2); y = np.clip(y, -1, 1); m = np.round(np.sign(y) * np.log1p(255 * abs(y)) / np.log(256) * 127) / 127
    return resample_poly(np.sign(m) * (256 ** abs(m) - 1) / 255, 2, 1).astype(np.float32)
def bed(it, w, noise, n, r):
    """One continuous background: 'tv' is wide-band read speech with short gaps, 'person' is half of another real phone conversation, 'noise' a real recording."""
    out = []; k = 0; files = list(it['bed'])
    while k < n:
        f = files[len(out) % len(files)]; x = load(f)
        if it['kind'] == 'tv': x = np.concatenate([x[int(.1 * SR):-int(.1 * SR)], np.zeros(int(r.uniform(.05, .6) * SR), np.float32)]); x = x / (np.sqrt(np.mean(x ** 2)) + 1e-6) * .05
        out.append(x); k += len(x)
    x = np.concatenate(out)[:n]; return x if it['kind'] == 'noise' else fftconvolve(x, room(r))[:n]
def one(arg):
    it, w, noise, dest = arg; r = random.Random(it['id']); sid = it['sid']
    c = load(f'{w}/audio/caller/{sid}.wav'); a = load(f'{w}/audio/agent/{sid}.wav'); d = len(a) - len(c); c = np.concatenate([np.zeros(max(0, d), np.float32), c]); a = np.concatenate([np.zeros(max(0, -d), np.float32), a]); n = min(len(a), len(c)); a, c = a[:n], c[:n]
    cs, as_ = T.segments(vad(pcm(c))), T.segments(vad(pcm(a))); level = active(c, cs)
    talk = []                                                            # the agent's sentences: joined across pauses under 0.8 s
    for s, e in as_:
        if talk and s - talk[-1][1] < .8 and not any(talk[-1][1] < y and x < s for x, y in cs): talk[-1][1] = e
        else: talk.append([s, e])
    talk = [(s, e) for s, e in talk if e - s >= 2.5 and not any(x < e and y > s - .5 for x, y in cs)]
    cuts = []; r.shuffle(it['own']); own = list(it['own']); put = []
    for i, (s, e) in enumerate(talk):
        if i % 2 != it['odd'] or not own: continue                       # every second sentence stays free of the caller
        src, x, y = own.pop(); u = load(f'{w}/audio/caller/{src}.wav')[int((x - .1) * SR):int((y + .1) * SR)]; t = r.uniform(s + .8, max(s + .8, e - 1.2)); k = int(t * SR)
        nxt = min([p for p, _ in cs if p > t] + [n / SR]); 
        if t + (y - x) + .3 > nxt or k + len(u) > n: continue
        f = np.minimum(1, np.minimum(np.arange(len(u)), np.arange(len(u))[::-1]) / 400); us = [(x_ , y_) for x_, y_ in T.segments(vad(pcm(np.concatenate([np.zeros(SR // 2, np.float32), u, np.zeros(SR // 2, np.float32)]))))]
        if not us: continue
        lu = np.sqrt(np.mean(u ** 2)) + 1e-6; c[k:k + len(u)] += (u * f * min(4, level / lu * .9)).astype(np.float32); put.append(dict(a=round(t + us[0][0] - .5, 3), b=round(t + us[-1][1] - .5, 3)))
    b = bed(it, w, noise, n, r) if it['kind'] != 'clean' else np.zeros(n, np.float32)
    bs = T.segments(vad(pcm(b / (abs(b).max() + 1e-6) * .5))) if it['kind'] in ('tv', 'person') else [(0, n / SR)]
    lb = active(phone(b), bs) if it['kind'] != 'clean' else 1
    b = b * (level / (lb + 1e-9)) * 10 ** (-it['down'] / 20)
    np.savez(f"{dest}/{it['id']}.npz", mix=pcm(phone(c + b)), clean=pcm(phone(c)), bed=pcm(phone(b)))
    return dict(it, own=None, dur=n / SR, talk=[(round(s, 3), round(e, 3)) for s, e in talk], put=put, caller=[(round(s, 3), round(e, 3)) for s, e in cs], bedsegs=[(round(s, 2), round(e, 2)) for s, e in bs])
def plan(w, noise, per):
    r = random.Random(1230); who = collections.defaultdict(list); utt = collections.defaultdict(list)
    for f in sorted(glob.glob(f'{w}/data/metadata/*.json')):
        sid = os.path.basename(f)[:-5]; m = json.load(open(f)); p = m['caller']['speaker_id']; who[p].append((sid, m['agent']['speaker_id']))
        for s in json.load(open(f'{w}/data/transcript/{sid}.json')):
            ws = T.words(s['human_transcript'])
            if s['speaker_role'] == 'caller' and ws and 'unk' not in ws and .25 < s['duration_ms'] / 1000 < 4: utt[p].append((sid, s['start_ms'] / 1000, (s['start_ms'] + s['duration_ms']) / 1000, ' '.join(ws)))
    ppl = sorted(p for p in who if len(who[p]) >= 3); r.shuffle(ppl); split = {p: SPLITS[i % 3] for i, p in enumerate(ppl)}
    tv = collections.defaultdict(list)
    for f in sorted(glob.glob(f'{noise}/clean_train/p*.wav')): tv[os.path.basename(f)[:4]].append(f)
    tvs = sorted(tv); r.shuffle(tvs); nf = sorted(f for f in glob.glob(f'{noise}/noise_train/*.wav') + glob.glob(f'{noise}/noise_test/*.wav')); r.shuffle(nf)
    out = []
    for p in ppl:
        k = SPLITS.index(split[p]); calls = who[p][:]; r.shuffle(calls); mates = [q for q in ppl if split[q] == split[p] and q != p]
        for j, (sid, ag) in enumerate(calls[:per]):
            for kind in ('tv', 'person', 'noise', 'clean') if j < per else ():
                if kind == 'tv': v = r.choice(tvs[k::3]); b = r.sample(tv[v], 30)
                elif kind == 'person': v = r.choice([q for q in mates if q != ag]); b = [f'{w}/audio/caller/{s}.wav' for s, _ in r.sample(who[v], min(5, len(who[v])))]
                elif kind == 'noise': b = [r.choice(nf[k::3])]; v = os.path.basename(b[0]).rsplit('_', 1)[0]
                else: b, v = [], ''
                own = [(s, x, y) for s, x, y, t in utt[p] if s != sid and set(t.split()) - T.CALLER_ACK]; 
                out.append(dict(id=f'{sid}-{kind}', sid=sid, who=p, split=split[p], kind=kind, down=LEVELS[len(out) // 4 % 5 if kind != 'noise' else (len(out) // 4 + 2) % 5], voice=v, bed=b, own=r.sample(own, min(12, len(own))), odd=j % 2))
    return out
if __name__ == '__main__':
    w, noise, dest = sys.argv[1:4]; per = int(sys.argv[4]) if len(sys.argv) > 4 else 3; os.makedirs(dest, exist_ok=True); P = plan(w, noise, per)
    print('manifest', hashlib.sha256(json.dumps(P, sort_keys=True).replace(w, 'W').replace(noise, 'N').encode()).hexdigest()[:16], len(P))
    with mp.get_context('spawn').Pool(4) as p: R = p.map(one, [(it, w, noise, dest) for it in P], chunksize=8)
    json.dump(R, open(f'{dest}/scenes.json', 'w')); C = collections.Counter
    print(C((x['split'], x['kind']) for x in R)); print('hours', sum(x['dur'] for x in R) / 3600, 'agent sentences', sum(len(x['talk']) for x in R), 'interruptions', sum(len(x['put']) for x in R)); print('callers', {s: len({x['who'] for x in R if x['split'] == s}) for s in SPLITS})
