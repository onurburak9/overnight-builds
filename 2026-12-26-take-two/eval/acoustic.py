"""Takes cut from real acoustic guitar (GuitarSet, see guitarset.py): real playing, a real room, planted holds and restarts.
eval/acoustic.py OUT N SEED same     one performance heard twice, by the mic and by the pickup, each with its own drift in pace. Easier than two real takes.
eval/acoustic.py OUT N SEED players  the same tune by three different players, each with their own voicings and rhythm. Harder than two real takes.SING=one, both or apart (a different line in each take) adds real singing (three clips from vocadito, CC BY 4.0) to the last take or to all; VOICE is its level against the guitar in dB."""
import sys, os, json, glob, numpy as np, soundfile as sf
SR = 11025; G = os.environ.get('GS', '/tmp/gs/wav'); IDX = {r['id']: r for r in json.load(open(G + '/index.json'))}
W = 552; H = W // 2; HANN = np.hanning(W + 1)[:-1]
def warp(x, src):
    """WSOLA along a map: src[k] is where output hop k reads from, in samples."""
    out = np.zeros(len(src) * H + W); prev = None
    for k, a in enumerate(src):
        a = int(a)
        if prev is not None:
            want = x[prev + H:prev + H + H]
            if len(want) == H:
                lo = max(0, a - 130); seg = x[lo:a + 130 + H]
                if len(seg) >= H: a = lo + int(np.argmax(np.correlate(seg, want, 'valid')))
        s = x[a:a + W]; out[k * H:k * H + len(s)] += s * HANN[:len(s)]; prev = a
    return out[:len(src) * H]
def ring(x, t, n, r, damp):
    """The last chord going on: read slowly through the quarter second before t, dying away. Or a hand on the strings."""
    if damp: y = np.zeros(n); k = min(n, int(.12 * SR)); y[:k] = x[t:t + k] * 0 + warp(x, np.linspace(max(0, t - 2200), t - 900, k // H + 1))[:k] * np.exp(-np.arange(k) / (.03 * SR)); return y
    y = warp(x, np.linspace(max(0, t - 2600), max(0, t - 700), n // H + 1))[:n]; y = np.pad(y, (0, n - len(y))); return y * np.exp(-np.arange(n) / SR * r.uniform(.6, 1.6))
def cut(x, ons, r, want):
    """one take: drift in pace, then events. Returns sound, events, marks (score second -> take second)."""
    n = len(x); K = np.arange(0, n / SR + 10, 5); sp = np.clip(np.exp(np.cumsum(r.normal(0, .02, len(K))) + r.uniform(-.06, .06)), .85, 1.18)
    ev = []; P = []; at = 0.; pos = 0.                                              # pieces of (from, to) in score seconds, with what comes between
    t = r.uniform(6, 16)
    for w in want:
        c = [o for k, o in enumerate(ons) if t < o < t + 8 and k and o - ons[k - 1] > .12 and o < n / SR - 5]
        if not c: break
        o = float(r.choice(c)); damp = bool(r.random() < .5)
        if w == 'break': L = float(r.uniform(.6, 3)); P.append((pos, o, L, damp)); ev.append(dict(kind='break', len=L, ringing=not damp, s=o)); pos = o
        else:
            b = float(np.exp(r.uniform(np.log(.6), np.log(9)))); q = [u for k, u in enumerate(ons) if 1 < u < o - .4 and k and u - ons[k - 1] > .1]
            if not q: break
            u = min(q, key=lambda v: abs(v - (o - b))); L = float(r.uniform(.1, 1.2)); P.append((pos, o, L, damp)); ev.append(dict(kind='restart', back=o - u, pause=L, s=o)); pos = u
        t = o + r.uniform(9, 16)
    P.append((pos, n / SR, 0, True)); out = []; T = 0.; marks = {}
    speed = lambda s: float(np.interp(s, K, sp))
    for i, (a, b, L, damp) in enumerate(P):
        src = []; s = a
        while s < b - .006: src.append(s * SR); s += H / SR * speed(s)
        y = warp(x, src)
        for u in range(int(np.ceil(a)), int(b) + 1): marks.setdefault(u, round(T + float(np.interp(u * SR, src, np.arange(len(src)))) * H / SR, 3))
        out.append(y); T += len(y) / SR
        if i < len(ev):
            z = ring(x, int(b * SR), int(L * SR), r, damp); k = 110; z[:k] *= np.linspace(0, 1, k); out[-1][-k:] *= np.linspace(1, .4, k); out.append(z); e = ev[i]; e['at'] = round(T - (0 if e['kind'] == 'restart' else 0), 3); T += len(z) / SR; e['resume'] = round(T, 3); e['beat'] = e['s'] * 2
    return np.concatenate(out), ev, sorted(marks.items())
def voice(n, r):
    """a sung line as long as the song, with breaths between"""
    v = [sf.read(f)[0] for f in sorted(glob.glob('/tmp/v/v?.wav'))]; o = [np.zeros(int(2 * SR))]
    while sum(map(len, o)) < n: y = v[int(r.integers(len(v)))]; o += [y / np.sqrt(np.mean(y ** 2)), np.zeros(int(r.uniform(1, 4) * SR))]
    return np.concatenate(o)[:n]
def post(y, how, r):
    n = len(y)
    if how == 'move': g = np.interp(np.arange(n) / n, [0, .5, .5 + .3 * SR / n, 1], [1, 1, .25, .25]); return y * g
    if how == 'agc':
        e = np.sqrt(np.convolve(y ** 2, np.ones(551) / 551, 'same')) + 1e-4; g = np.empty(n // 110 + 1); c = .1; e = e[::110]      # fast down, slow up
        for i in range(len(g)): x = e[min(i, len(e) - 1)]; c += (x - c) * (.3 if x > c else .008); g[i] = min(20, .2 / c)
        return np.tanh(y * np.interp(np.arange(n), np.arange(len(g)) * 110, g))
    if how == 'aac':
        import subprocess, tempfile; d = tempfile.mkdtemp(); sf.write(d + '/a.wav', np.clip(y, -1, 1), SR); subprocess.run(f'ffmpeg -v error -i {d}/a.wav -c:a aac -b:a 24k {d}/b.m4a && ffmpeg -v error -i {d}/b.m4a -ar {SR} {d}/c.wav', shell=True, check=True); return sf.read(d + '/c.wav')[0]
    if how == 'talk': w = voice(n, r); return y + w[::-1] * np.sqrt(np.mean(y ** 2)) * 10 ** (-15 / 20)
    return y
def main(out, N, seed, mode):
    os.makedirs(out, exist_ok=True); r = np.random.default_rng(seed); truth = []; tunes = sorted({i.split('_')[1] for i in IDX})
    for q in range(N):
        kind = 'comp' if mode == 'players' or r.random() < .6 else 'solo'; pl = [str(p) for p in r.permutation(6)[:3]]
        if mode == 'same': pl = [pl[0]] * 2
        ch = ['mic', 'mix'] if mode == 'same' else ['mic'] * 3; pool = [t for t in r.permutation(tunes) if all(f'0{p}_{t}_{kind}_{c}_midi' in IDX for p, c in zip(pl, ch))][:3]
        com = r.random() < .5; takes = []
        sing = os.environ.get('SING'); line = np.random.default_rng(seed * 100 + q)
        for k, (p, c) in enumerate(zip(pl, ch)):
            x = []; ons = []; T = 0
            for t in pool:
                R = IDX[f'0{p}_{t}_{kind}_{c}_midi']; y = sf.read(f'{G}/{R["id"]}.wav')[0]; y = y / (np.percentile(np.abs(y), 99.5) + 1e-9) * .5; y[:80] *= np.linspace(0, 1, 80); y[-80:] *= np.linspace(1, 0, 80)
                ons += [T + n[0] for n in R['notes'] if n[0] < len(y) / SR - .3]; x.append(y); T += len(y) / SR
            x = np.concatenate(x)
            if sing in ('both', 'apart') or sing == 'one' and k == len(pl) - 1:
                w = voice(len(x) + SR, np.random.default_rng(seed * 100 + q + (5000 * k if sing == 'apart' else 0))); d = int(line.uniform(0, .15) * SR); x = x + w[d:d + len(x)] * np.sqrt(np.mean(x ** 2)) * 10 ** (float(os.environ.get('VOICE', -6)) / 20)
            o = sorted(ons); ons = [u for i, u in enumerate(o) if not i or u - o[i - 1] > .06]
            want = [str(w) for w in r.choice(['break', 'restart'], int(r.integers(1, 4)))]; y, ev, m = cut(x, ons, r, want)
            y = y * r.uniform(.15, .9); y = y + r.normal(0, 10 ** (-r.uniform(45, 60) / 20), len(y)); y = post(y, os.environ.get('POST') if k % 2 else None, np.random.default_rng(seed + q)); sf.write(f'{out}/{q:02d}{k}.wav', np.clip(y, -1, 1), SR); takes.append(dict(events=ev, marks=m, dur=len(y) / SR))
        truth.append(dict(id=q, piece=f'{kind} {"+".join(pool)} by {pl}', common=None, takes=takes))
    json.dump(truth, open(out + '/truth.json', 'w')); print(out, [round(t['dur']) for r in truth for t in r['takes']])
if __name__ == '__main__': main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
