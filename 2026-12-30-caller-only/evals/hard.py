"""Harder rooms, laid over the quiet calls of a split. show: three voices taking turns, 6 dB up or down each time, some 6 dB louder 'adverts'; on: a TV that starts in the middle of the call; cutoff: one that stops there;
echo: the agent's own (human) voice coming back from a speakerphone; hand: from the middle on the caller is 12 dB quieter, no TV (someone else has the phone). Levels as in mix.py.
usage: hard.py WORK_DIR NOISE_DIR MIX_DIR OUT_DIR HEAR_OUT SPLIT[,SPLIT]"""
import glob, json, os, random, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np
from evals.mix import SR, LEVELS, T, active, fftconvolve, load, pcm, phone, room, vad
KINDS = ('show', 'on', 'cutoff', 'echo', 'hand')
def one(a):
    s, kind, down, voices, w, d, out, hear = a; i = f"{s['sid']}-{kind}"; r = random.Random(i); c = np.load(f"{d}/{s['id']}.npz")['clean'].astype(np.float32) / 32767; n = len(c); level = active(c, s['caller']); mid = s['talk'][len(s['talk']) // 2][0] + 1. if len(s['talk']) > 1 else s['dur'] / 2; b = np.zeros(n, np.float32)
    if kind == 'hand': c = c.copy(); k = int((mid - 1) * SR); c[k:] *= 10 ** (-12 / 20)
    elif kind == 'echo':
        a_ = load(f"{w}/audio/agent/{s['sid']}.wav"); a_ = np.concatenate([np.zeros(max(0, n - len(a_)), np.float32), a_])[-n:]; b = fftconvolve(a_, room(r))[:n]; b = np.concatenate([np.zeros(int(.15 * SR)), b])[:n]
    else:
        k = 0; H = [room(r) for _ in range(3)]
        while k < n:
            v = r.randrange(3 if kind == 'show' else 1); x = load(r.choice(voices[v]))[int(.1 * SR):-int(.1 * SR)]; x = x / (np.sqrt(np.mean(x ** 2)) + 1e-6) * .05 * (10 ** (r.choice((-6, -3, 0, 0, 3, 6)) / 20) if kind == 'show' else 1); y = fftconvolve(x, H[v])[:n - k]; b[k:k + len(y)] += y; k += len(x) + int(r.uniform(0, .5) * SR)
        if kind == 'on': b[:int(mid * SR)] = 0
        if kind == 'cutoff': b[int(mid * SR):] = 0
    if kind != 'hand':
        g = T.segments(vad(pcm(b / (abs(b).max() + 1e-6) * .5))); b = b * level / (active(phone(b), g) + 1e-9) * 10 ** (-down / 20)
    x = pcm(phone(b) + c); np.savez(f'{out}/{i}.npz', mix=x, clean=pcm(c), bed=pcm(phone(b))); os.makedirs(f'{hear}/off-mix', exist_ok=True); np.save(f'{hear}/off-mix/{i}.npy', vad(x)); return dict(s, id=i, kind=kind, down=down, mid=mid)
if __name__ == '__main__':
    w, noise, d, out, hear, sp = sys.argv[1:7]; os.makedirs(out, exist_ok=True); S = [s for s in json.load(open(f'{d}/scenes.json')) if s['kind'] == 'clean' and s['split'] in sp.split(',') and len(s['talk']) > 1]; r = random.Random(31); tv = {}
    for f in sorted(glob.glob(f'{noise}/clean_train/p*.wav')): tv.setdefault(os.path.basename(f)[:4], []).append(f)
    V = sorted(tv); J = [(s, k, LEVELS[(i + j) % 5], [tv[v] for v in r.sample(V, 3)], w, d, out, hear) for i, s in enumerate(S) for j, k in enumerate(KINDS)]
    with mp.get_context('spawn').Pool(4) as p: R = p.map(one, J, chunksize=8)
    json.dump(R, open(f'{out}/scenes.json', 'w')); print(len(R), 'harder scenes')
