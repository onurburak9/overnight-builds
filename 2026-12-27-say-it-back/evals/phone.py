"""Telephone channel: band-pass, G.711 mu-law, packet loss with concealment, AGC, line noise."""
import numpy as np
from scipy.signal import butter, sosfilt, resample_poly
from math import gcd

def resample(x, sr_in, sr_out):
    if sr_in == sr_out:
        return x.astype(np.float32)
    g = gcd(sr_in, sr_out)
    return resample_poly(x, sr_out // g, sr_in // g).astype(np.float32)

def mulaw_roundtrip(x, mu=255.0):
    x = np.clip(x, -1, 1)
    y = np.sign(x) * np.log1p(mu * np.abs(x)) / np.log1p(mu)
    q = np.round((y + 1) / 2 * 255) / 255 * 2 - 1          # 8-bit quantisation
    return (np.sign(q) * np.expm1(np.abs(q) * np.log1p(mu)) / mu).astype(np.float32)

def bandpass(x, sr, lo=300.0, hi=3400.0):
    sos = butter(4, [lo, min(hi, sr / 2 * 0.95)], btype="band", fs=sr, output="sos")
    return sosfilt(sos, x).astype(np.float32)

def packet_loss(x, sr, rate, rng, frame_ms=20):
    """Drop 20 ms frames at `rate`; conceal by repeating the last good frame, attenuated."""
    if rate <= 0:
        return x
    n = int(sr * frame_ms / 1000)
    y = x.copy()
    last = np.zeros(n, np.float32)
    for i in range(0, len(x) - n + 1, n):
        if rng.random() < rate:
            y[i:i + n] = last * 0.7
            last = last * 0.7
        else:
            last = y[i:i + n].copy()
    return y

def agc(x, sr, target_rms=0.1, win_s=0.5):
    n = max(1, int(sr * win_s))
    p = np.convolve(x.astype(np.float64) ** 2, np.ones(n) / n, mode="same")
    g = target_rms / np.sqrt(p + 1e-6)
    g = np.clip(g, 0.2, 4.0)
    # slow gain: smooth again
    g = np.convolve(g, np.ones(n) / n, mode="same")
    return np.clip(x * g, -1, 1).astype(np.float32)

def channel(x, sr, rng, *, loss=0.0, noise_db=-45.0, use_agc=True, out_sr=16000):
    """Far-end audio as an agent would receive it from a SIP trunk, resampled to out_sr."""
    y = resample(x, sr, 8000)
    y = bandpass(y, 8000)
    if noise_db is not None:
        y = y + (10 ** (noise_db / 20)) * rng.standard_normal(len(y)).astype(np.float32)
    if use_agc:
        y = agc(y, 8000)
    y = mulaw_roundtrip(y)
    y = packet_loss(y, 8000, loss, rng)
    return resample(y, 8000, out_sr)


def wideband(x, sr, rng, *, noise_db=-45.0):
    """An HD voice call (G.722-like): 50-7,000 Hz at 16 kHz, 8-bit mu-law companding, same level control and noise as `channel`."""
    y = resample(x, sr, 16000)
    y = bandpass(y, 16000, 50.0, 7000.0) + (10 ** (noise_db / 20)) * rng.standard_normal(len(y)).astype(np.float32)
    return mulaw_roundtrip(agc(y, 16000))
