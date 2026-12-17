import numpy as np

from clipfactory import noise as N


def _tone(sec=4.0, sr=16000):
    t = np.arange(int(sec * sr)) / sr
    x = 0.3 * np.sin(2 * np.pi * 220 * t).astype(np.float32)
    x[: sr] = 0  # a silent first second must not lower the measured speech power
    return x


def test_snr_is_measured_on_speech_frames():
    x = _tone()
    for kind in ("pink", "babble"):
        y = N.add_noise(x, kind, 10.0, seed=3)
        assert y.shape == x.shape and np.abs(y).max() <= 0.99 + 1e-6
        scale = 1.0
        if np.abs(x + 0).max() > 0:  # undo any peak limiting before measuring
            scale = np.dot(y, x) / np.dot(x, x)
        noise = y / scale - x
        snr = 10 * np.log10(N.speech_power(x) / np.mean(noise ** 2))
        assert abs(snr - 10.0) < 0.5, (kind, snr)


def test_same_seed_same_noise_and_silence_stays_safe():
    x = _tone()
    assert np.array_equal(N.add_noise(x, "pink", 5, 1), N.add_noise(x, "pink", 5, 1))
    z = np.zeros(1000, dtype=np.float32)
    assert np.array_equal(N.add_noise(z, "pink", 10), z)
