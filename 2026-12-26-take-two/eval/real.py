"""Real electric guitar (dry), the same passage played twice inside one recording, found on GitHub. Private test input,
never published. From each pair makes two 'takes': a is as played; b is the other pass, played 8% faster or slower by
ffmpeg, in a small room with noise, with a hold or a restart cut in at a struck note. python3 -I-safe: reads wav only.
python3 eval/real.py /tmp/real/pairs OUT"""
import sys, os, json, random, subprocess, numpy as np, soundfile as sf
from scipy.signal import resample_poly, fftconvolve
src, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True); SR = 22050; truth = []; q = 0; r = random.Random(3); g = np.random.default_rng(3)
def onset(x, t):  # nearest clear attack to t
    h = SR // 100; e = np.array([np.sqrt(np.mean(x[i:i + h] ** 2)) for i in range(0, len(x) - h, h)]); d = e[2:] - e[:-2]; w = np.arange(max(0, int(t * 100) - 60), min(len(d), int(t * 100) + 60)); return (w[np.argmax(d[w])]) / 100
def room(x, snr):
    n = int(.25 * SR); ir = g.standard_normal(n) * np.exp(-6.9 * np.arange(n) / n); w = fftconvolve(x, ir)[:len(x)]; y = x + .3 * w * np.std(x) / np.std(w); return y + g.standard_normal(len(y)) * np.std(y) * 10 ** (-snr / 20)
def tempo(x, k):
    sf.write('/tmp/x1.wav', x, SR); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', '/tmp/x1.wav', '-af', f'atempo={k}', '/tmp/x2.wav'], check=True); return sf.read('/tmp/x2.wav')[0]
for p in (1, 2, 3):
    A, B = [resample_poly(sf.read(f'{src}/p{p}_{c}.wav')[0], 1, 2) for c in 'ab']
    for kind in ('none', 'hold', 'hold', 'back', 'back', 'back'):
        for swap in (0, 1):
            a, b = (B, A) if swap else (A, B); k = r.choice([.92, .96, 1.04, 1.08]); b = tempo(b, k); D = len(b) / SR; ev = []; f = int(.012 * SR); up = np.linspace(0, 1, f)
            t = onset(b, r.uniform(.4, .7) * D); i = int(t * SR); fade = np.exp(-np.arange(SR * 6) / SR * 3)
            if kind == 'hold':
                L = r.uniform(.8, 2.5); n = int(L * SR); tail = np.zeros(n); b = np.concatenate([b[:i - f], b[i - f:i] * up[::-1], tail, b[i:]]); ev = [dict(kind='break', at=t, len=L)]
            if kind == 'back':
                bk = r.uniform(1.6, 5); u = onset(b, max(.4, t - bk)); ps = r.choice([0, .3, .8]); j = int(u * SR); b = np.concatenate([b[:i - f], b[i - f:i] * up[::-1], np.zeros(int(ps * SR)), b[j:]]); ev = [dict(kind='restart', at=t, resume=t + ps, pause=ps, back=t - u)]
            for c, x in (('a', a), ('b', b)): y = room(x, r.uniform(20, 32)); sf.write(f'{out}/{q:02d}{c}.wav', (.6 * y / np.abs(y).max()).astype(np.float32), SR, subtype='PCM_16')
            truth.append(dict(id=q, pair=p, tempo=k, events=ev)); q += 1
json.dump(truth, open(f'{out}/truth.json', 'w')); print(q)
