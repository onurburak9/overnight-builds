"""Does a filter, wrapped the usual way for LiveKit (resample to its rate, filter, resample back, make the frame the old length), give back all of the caller?
Compares forcing each frame to length with keeping the remainder. usage: plumbing.py"""
import sys, glob; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np
from livekit import rtc
def rs(a, b): return None if a == b else rtc.AudioResampler(input_rate=a, output_rate=b, num_channels=1, quality=rtc.AudioResamplerQuality.MEDIUM)
def push(r, x, rate): return x if r is None else np.concatenate([np.zeros(0, np.int16)] + [np.frombuffer(f.data, np.int16) for f in r.push(rtc.AudioFrame(x.tobytes(), rate, 1, len(x)))])
def run(x, rate, ms, keep, inner=16000):
    d, u = rs(rate, inner), rs(inner, rate); n = rate * ms // 1000; out = []; q = np.zeros(0, np.int16); lost = pad = 0; primed = False
    for i in range(0, len(x) - n + 1, n):
        y = push(d, x[i:i + n], rate); y = push(u, y, inner) if len(y) else y
        if keep:
            q = np.concatenate([q, y]); primed = primed or len(q) >= 2 * n
            if primed and len(q) >= n: out.append(q[:n]); q = q[n:]
            else: out.append(np.zeros(n, np.int16)); pad += n if primed else 0
        else: lost += max(0, len(y) - n); pad += max(0, n - len(y)) if i > rate // 2 else 0; out.append(np.concatenate([y[:n], np.zeros(max(0, n - len(y)), np.int16)]))
    return lost / len(x) * 100, pad / len(x) * 100
if __name__ == '__main__':
    r = np.random.default_rng(0); print('share of the caller lost / filled with silence, %')
    for rate in (8000, 16000, 24000, 48000):
        x = (r.standard_normal(rate * 10) * 3000).astype(np.int16)
        print(rate, {ms: tuple(tuple(round(float(v), 1) for v in run(x, rate, ms, k)) for k in (False, True)) for ms in (10, 20, 50)}, '(forced), (kept)')
