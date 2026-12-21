"""How much of each noise file alone the stock Silero VAD reads as speech (3:17 run). python -m courtside.noise_share"""
from __future__ import annotations
from .audio import read_wav, resample, SR, MODELS
from . import asr

FILES = ["noise_train_Babble_1.wav", "noise_test_Babble_1.wav", "noise_train_Babble_2.wav", "noise_test_Babble_2.wav", "noise_train_Cafe_1.wav"]


def main():
    for f in FILES:
        a, sr = read_wav(MODELS / "noise" / f)
        a = resample(a, sr)[: 120 * SR]
        a = a / (abs(a).max() + 1e-9) * 0.3
        segs = asr.vad_segments(a)
        dur = len(a) / SR
        print(f, round(dur), "s, stock VAD reads", f"{sum(e - s for s, e, _, _ in segs) / dur:.0%}", "as speech")


if __name__ == "__main__":
    main()
