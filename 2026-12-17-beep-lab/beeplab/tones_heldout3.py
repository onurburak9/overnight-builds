"""HELD-OUT 3 beep shapes (final test set). Written Dec 18 ~3:35 AM after the outside review (H3) found that
held-out 1/2 had informed detector tuning. Written before any detector run on them and frozen
(results/frozen_heldout3.sha256). Shapes absent from dev, held-out 1 and held-out 2: band-limited square
(odd harmonics), triangle, three-note melody, vibrato, very low and very long tones, a beep cut by a
loss burst, and a pair of identical short pips."""
import numpy as np
from .tones import _ramp, sine

def _bl(f, d, sr, amp, kind):
    tt = np.arange(int(sr * d)) / sr; x = np.zeros_like(tt)
    for k in range(1, 40, 2):
        if f * k > 3300: break
        x += (np.sin(2 * np.pi * f * k * tt) / k) if kind == "square" else ((-1) ** ((k - 1) // 2) * np.sin(2 * np.pi * f * k * tt) / k ** 2)
    x = amp * x / max(1e-9, np.abs(x).max())
    return _ramp(x.astype(np.float32), sr, 6)

def heldout3_beep(rng, sr):
    kind = ["square", "triangle", "melody3", "vibrato", "low", "long", "lossburst", "pips"][int(rng.integers(8))]
    amp = float(rng.uniform(0.06, 0.3))
    if kind in ("square", "triangle"):
        f = float(rng.uniform(450, 1100)); x = _bl(f, float(rng.uniform(0.2, 0.6)), sr, amp, kind)
    elif kind == "melody3":
        f = float(rng.uniform(500, 900)); d = float(rng.uniform(0.09, 0.16))
        x = np.concatenate([sine(f * r, d, sr, amp, 4) for r in (1.0, 1.25, 1.5)])
    elif kind == "vibrato":
        f = float(rng.uniform(600, 1500)); d = float(rng.uniform(0.3, 0.7)); tt = np.arange(int(sr * d)) / sr
        ph = 2 * np.pi * f * tt + (0.02 * f / 6.0) * np.sin(2 * np.pi * 6.0 * tt)
        x = _ramp((amp * np.sin(ph)).astype(np.float32), sr, 8)
    elif kind == "low":
        f = float(rng.uniform(330, 400)); x = sine(f, float(rng.uniform(0.3, 0.7)), sr, amp)
    elif kind == "long":
        f = float(rng.uniform(700, 1400)); x = sine(f, float(rng.uniform(1.0, 1.4)), sr, amp)
    elif kind == "lossburst":
        f = float(rng.uniform(600, 1600)); x = sine(f, float(rng.uniform(0.35, 0.7)), sr, amp).copy()
        i = int(sr * float(rng.uniform(0.08, 0.2))); x[i:i + int(sr * 0.06)] = 0
    else:
        f = float(rng.uniform(800, 1600)); d = float(rng.uniform(0.07, 0.11))
        x = np.concatenate([sine(f, d, sr, amp, 3), np.zeros(int(sr * 0.08), np.float32), sine(f, d, sr, amp, 3)])
    return x.astype(np.float32), {"shape": kind, "freq": f, "dur": len(x) / sr}
