"""HELD-OUT beep shapes. Written before any tuning and frozen (Dec 17, 11:40 PM run).
Do not tune the detector against these. Shapes seen on real systems: dual tones, chirps and sweeps,
slow ramped edges, beeps cut short, harmonic (square-ish) beeps, and triple beeps."""
import numpy as np
from .tones import _ramp, sine, dual

def _sweep(f0, f1, dur, sr, amp):
    t = np.arange(int(sr * dur)) / sr
    ph = 2 * np.pi * (f0 * t + (f1 - f0) * t ** 2 / (2 * dur))
    return _ramp((amp * np.sin(ph)).astype(np.float32), sr, 5)

def heldout_beep(rng, sr):
    kind = ["dual", "chirp", "sweep", "ramped", "short", "harmonic", "triple", "low"][int(rng.integers(8))]
    amp = float(rng.uniform(0.1, 0.4))
    if kind == "dual":
        f1 = float(rng.uniform(600, 1200)); f2 = f1 * float(rng.uniform(1.2, 1.6)); d = float(rng.uniform(0.2, 0.8))
        x = dual(f1, f2, d, sr, amp); meta = {"freq": f1, "freq2": f2}
    elif kind == "chirp":
        f0 = float(rng.uniform(700, 1400)); d = float(rng.uniform(0.12, 0.3))
        x = _sweep(f0, f0 * 1.5, d, sr, amp); meta = {"freq": f0}
    elif kind == "sweep":
        f0 = float(rng.uniform(500, 1500)); d = float(rng.uniform(0.4, 1.0))
        x = _sweep(f0, f0 * float(rng.uniform(0.8, 1.25)), d, sr, amp); meta = {"freq": f0}
    elif kind == "ramped":
        f = float(rng.uniform(500, 1900)); d = float(rng.uniform(0.3, 1.0))
        x = sine(f, d, sr, amp, ramp_ms=120); meta = {"freq": f}
    elif kind == "short":
        f = float(rng.uniform(500, 1900)); d = float(rng.uniform(0.09, 0.13))
        x = sine(f, d, sr, amp, 3); meta = {"freq": f}
    elif kind == "harmonic":
        f = float(rng.uniform(450, 1100)); d = float(rng.uniform(0.2, 0.7))
        t = np.arange(int(sr * d)) / sr
        x = _ramp((amp * 0.7 * np.tanh(3 * np.sin(2 * np.pi * f * t))).astype(np.float32), sr, 5); meta = {"freq": f}
    elif kind == "triple":
        f = float(rng.uniform(700, 1500)); d = 0.12
        g = np.zeros(int(sr * 0.08), np.float32)
        x = np.concatenate([sine(f, d, sr, amp), g, sine(f, d, sr, amp), g, sine(f, d, sr, amp)]); meta = {"freq": f}
    else:  # low
        f = float(rng.uniform(380, 460)); d = float(rng.uniform(0.3, 0.9))
        x = sine(f, d, sr, amp); meta = {"freq": f}
    meta.update({"shape": kind, "dur": len(x) / sr})
    return x, meta
