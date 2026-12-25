"""Tone synths. DEV shapes are used for tuning; HELDOUT shapes live in tones_heldout.py, written
separately and frozen before tuning. Plus known non-beep tones used as negatives."""
import numpy as np

def _ramp(x, sr, ms):
    n = min(len(x) // 2, int(sr * ms / 1000))
    if n > 0:
        w = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))
        x[:n] *= w
        x[-n:] *= w[::-1]
    return x

def sine(freq, dur, sr, amp=0.3, ramp_ms=5):
    t = np.arange(int(sr * dur)) / sr
    return _ramp((amp * np.sin(2 * np.pi * freq * t)).astype(np.float32), sr, ramp_ms)

def dual(f1, f2, dur, sr, amp=0.3, ramp_ms=5):
    t = np.arange(int(sr * dur)) / sr
    x = amp / 2 * (np.sin(2 * np.pi * f1 * t) + np.sin(2 * np.pi * f2 * t))
    return _ramp(x.astype(np.float32), sr, ramp_ms)

def dev_beep(rng, sr):
    """Dev beep (v2 dev set): generic families. 40% sine 440-2000 Hz 0.15-1.0 s, 15% dual (ratio 1.1-2.5),
    15% linear sweep (+-40%), 15% train of 2-3 pieces, 15% short sine 0.08-0.15 s. Returns (audio, meta)."""
    amp = float(rng.uniform(0.15, 0.4)); u = rng.random()
    if u < 0.4:
        f = float(rng.uniform(440, 2000)); d = float(rng.uniform(0.15, 1.0))
        return sine(f, d, sr, amp), {"shape": "sine", "freq": f, "dur": d}
    if u < 0.55:
        f = float(rng.uniform(440, 1000)); r = float(rng.uniform(1.1, 2.5)); d = float(rng.uniform(0.2, 0.8))
        return dual(f, f * r, d, sr, amp), {"shape": "dual", "freq": f, "dur": d}
    if u < 0.7:
        f0 = float(rng.uniform(500, 1500)); f1 = f0 * float(rng.uniform(0.6, 1.4)); d = float(rng.uniform(0.15, 0.8))
        t = np.arange(int(sr * d)) / sr
        x = _ramp((amp * np.sin(2 * np.pi * (f0 * t + (f1 - f0) * t ** 2 / (2 * d)))).astype(np.float32), sr, 5)
        return x, {"shape": "sweep", "freq": f0, "dur": d}
    if u < 0.85:
        f = float(rng.uniform(500, 1800)); pd = float(rng.uniform(0.07, 0.15)); gp = float(rng.uniform(0.04, 0.1))
        k = int(rng.integers(2, 4)); g = np.zeros(int(sr * gp), np.float32)
        x = np.concatenate(sum([[sine(f, pd, sr, amp), g] for _ in range(k)], [])[:-1])
        return x, {"shape": "train", "freq": f, "dur": len(x) / sr}
    f = float(rng.uniform(440, 2000)); d = float(rng.uniform(0.08, 0.15))
    return sine(f, d, sr, amp, 3), {"shape": "short", "freq": f, "dur": d}

# ---- negatives: tones that are not a voicemail beep
DTMF_LOW = [697, 770, 852, 941]
DTMF_HIGH = [1209, 1336, 1477, 1633]

def dtmf(digits, sr, on=0.08, off=0.08, amp=0.3):
    rng = np.random.default_rng(len(digits))
    keys = "123A456B789C*0#D"
    out = []
    for ch in digits:
        k = keys.index(ch)
        out += [dual(DTMF_LOW[k // 4], DTMF_HIGH[k % 4], on, sr, amp), np.zeros(int(sr * off), np.float32)]
    return np.concatenate(out)

def ringback_us(sr, cycles=2):
    seg = [dual(440, 480, 2.0, sr, 0.25), np.zeros(int(sr * 4.0), np.float32)]
    return np.concatenate(seg * cycles)

def ringback_uk(sr, cycles=2):
    on = dual(400, 450, 0.4, sr, 0.25)
    gap = np.zeros(int(sr * 0.2), np.float32)
    return np.concatenate([on, gap, on, np.zeros(int(sr * 2.0), np.float32)] * cycles)

def hold_music(sr, dur, rng):
    """Simple synthetic melody with harmonics and a soft chord, notes 0.15-0.5 s."""
    out, t = [], 0.0
    scale = [261.6, 293.7, 329.6, 349.2, 392.0, 440.0, 493.9, 523.3]
    while t < dur:
        d = float(rng.uniform(0.15, 0.5))
        f = scale[rng.integers(len(scale))] * (2 if rng.random() < 0.3 else 1)
        tt = np.arange(int(sr * d)) / sr
        env = np.exp(-tt * 3)
        note = sum((0.5 ** h) * np.sin(2 * np.pi * f * (h + 1) * tt) for h in range(4))
        chord = 0.3 * (np.sin(2 * np.pi * f * 1.25 * tt) + np.sin(2 * np.pi * f * 1.5 * tt))
        out.append((0.12 * env * (note + chord)).astype(np.float32))
        t += d
    return np.concatenate(out)

def notification(sr, rng):
    """Phone-notification style chime: two short sine pings 1-2 kHz with fast decay (human side)."""
    out = []
    for _ in range(int(rng.integers(1, 3))):
        f = float(rng.uniform(900, 2000))
        d = float(rng.uniform(0.08, 0.25))
        tt = np.arange(int(sr * d)) / sr
        out += [(0.25 * np.exp(-tt * 12) * np.sin(2 * np.pi * f * tt)).astype(np.float32),
                np.zeros(int(sr * 0.06), np.float32)]
    return np.concatenate(out)

def appliance_beep(sr, rng):
    """Microwave / car style beeps: 2-4 repeats of a 2-3 kHz square-ish tone (human side)."""
    f = float(rng.uniform(2000, 3000))
    out = []
    for _ in range(int(rng.integers(2, 5))):
        tt = np.arange(int(sr * 0.25)) / sr
        out += [(0.2 * np.sign(np.sin(2 * np.pi * f * tt))).astype(np.float32), np.zeros(int(sr * 0.25), np.float32)]
    return np.concatenate(out)

SIT_FREQS = (913.8, 1370.6, 1776.7)

def sit(sr, variant=0, amp=0.3):
    """Special Information Tone: three ascending tones, 274 or 380 ms each."""
    durs = [(0.274, 0.274, 0.380), (0.380, 0.274, 0.380), (0.274, 0.380, 0.380)][variant % 3]
    return np.concatenate([sine(f, d, sr, amp, 3) for f, d in zip(SIT_FREQS, durs)])
