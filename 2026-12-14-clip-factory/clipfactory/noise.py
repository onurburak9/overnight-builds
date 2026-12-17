"""Robustness test: add background noise to a benchmark stream at a set signal-to-noise ratio.

Kinds:
- pink: steady 1/f noise (fan, room tone, hiss).
- babble: the stream itself, delayed by several different offsets, sped up / slowed down a little and
  summed, so it sounds like other people talking in the background (the hardest kind for VAD and ASR).

SNR is measured against the stream's speech power (frames above -40 dB of its peak), so a quiet stretch
does not make the noise look louder. Labels do not move: the timings in truth.json stay valid.

Usage: python -m clipfactory.noise IN.wav OUT.wav --kind babble --snr 10 [--seed 1]
"""
from __future__ import annotations

import argparse
import subprocess

import numpy as np

SR = 16000


def speech_power(x: np.ndarray, frame: int = 512) -> float:
    n = len(x) // frame
    if n == 0:
        return float(np.mean(x ** 2)) if len(x) else 0.0
    fr = x[: n * frame].reshape(n, frame)
    p = np.mean(fr ** 2, axis=1)
    peak = p.max()
    if peak <= 0:
        return 0.0
    voiced = p[p > peak * 1e-4]  # within 40 dB of the loudest frame
    return float(voiced.mean())


def pink(n: int, rng: np.random.Generator) -> np.ndarray:
    white = rng.standard_normal(n)
    f = np.fft.rfft(white)
    k = np.arange(len(f), dtype=float)
    k[0] = 1.0
    out = np.fft.irfft(f / np.sqrt(k), n)
    return out.astype(np.float32)


def babble(x: np.ndarray, rng: np.random.Generator, voices: int = 6) -> np.ndarray:
    n = len(x)
    out = np.zeros(n, dtype=np.float32)
    for _ in range(voices):
        shift = int(rng.integers(n // 7, n - n // 7)) if n > 14 else 0
        speed = float(rng.uniform(0.9, 1.1))
        idx = (np.arange(n) * speed).astype(np.int64) % n
        out += np.roll(x[idx], shift)
    return out


def add_noise(x: np.ndarray, kind: str = "pink", snr_db: float = 10.0, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    noise = pink(len(x), rng) if kind == "pink" else babble(x, rng)
    ps, pn = speech_power(x), float(np.mean(noise ** 2))
    if ps <= 0 or pn <= 0:
        return x.copy()
    noise *= np.sqrt(ps / (pn * 10 ** (snr_db / 10)))
    y = x + noise
    peak = np.abs(y).max()
    if peak > 0.99:
        y *= 0.99 / peak
    return y.astype(np.float32)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--kind", choices=["pink", "babble"], default="pink")
    ap.add_argument("--snr", type=float, default=10.0)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    from .ingest import load_audio
    y = add_noise(load_audio(a.inp), a.kind, a.snr, a.seed)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    a.out], input=y.tobytes(), check=True)


if __name__ == "__main__":
    main()
