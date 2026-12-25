"""HELD-OUT 2 beep shapes. Written Dec 17 ~11:37 PM, BEFORE detector v2 work began, and frozen.
New parameter ranges and shapes absent from held-out 1: AM-modulated beep, beep with echo, 425 Hz
European-style tone, two-note up beep, beep under line noise burst, and plain sines at new ranges."""
import numpy as np
from .tones import _ramp, sine

def heldout2_beep(rng, sr):
    kind = ["am", "echo", "eu425", "twonote", "noisy", "sine_hi", "dual_wide"][int(rng.integers(7))]
    amp = float(rng.uniform(0.08, 0.35))
    t = lambda d: np.arange(int(sr * d)) / sr
    if kind == "am":
        f = float(rng.uniform(600, 1800)); d = float(rng.uniform(0.25, 0.8)); tt = t(d)
        x = amp * (0.75 + 0.25 * np.sin(2 * np.pi * float(rng.uniform(8, 20)) * tt)) * np.sin(2 * np.pi * f * tt)
        x = _ramp(x.astype(np.float32), sr, 8)
    elif kind == "echo":
        f = float(rng.uniform(500, 1600)); d = float(rng.uniform(0.2, 0.6))
        b = sine(f, d, sr, amp); dl = int(sr * float(rng.uniform(0.03, 0.09)))
        x = np.concatenate([b, np.zeros(dl, np.float32)]); x[dl:] += 0.4 * b
    elif kind == "eu425":
        f = 425.0; d = float(rng.uniform(0.2, 0.6)); x = sine(f, d, sr, amp)
    elif kind == "twonote":
        f = float(rng.uniform(600, 1100)); d = float(rng.uniform(0.1, 0.2))
        x = np.concatenate([sine(f, d, sr, amp, 4), sine(f * 1.33, d, sr, amp, 4)])
    elif kind == "noisy":
        f = float(rng.uniform(500, 1800)); d = float(rng.uniform(0.25, 0.7))
        x = sine(f, d, sr, amp) + (amp * 0.25 * rng.standard_normal(int(sr * d))).astype(np.float32)
    elif kind == "sine_hi":
        f = float(rng.uniform(1800, 2150)); d = float(rng.uniform(0.15, 0.5)); x = sine(f, d, sr, amp)
    else:
        f1 = float(rng.uniform(450, 800)); f2 = f1 * float(rng.uniform(1.8, 2.4)); d = float(rng.uniform(0.25, 0.6)); tt = t(d)
        x = _ramp((amp / 2 * (np.sin(2 * np.pi * f1 * tt) + np.sin(2 * np.pi * f2 * tt))).astype(np.float32), sr, 5)
        f = f1
    return x.astype(np.float32), {"shape": kind, "freq": f, "dur": len(x) / sr}
