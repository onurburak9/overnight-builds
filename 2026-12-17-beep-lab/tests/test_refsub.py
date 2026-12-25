import numpy as np
from beeplab import refsub, detect

SR = 16000

def test_zero_reference_is_identity():
    y = (np.random.default_rng(0).standard_normal(SR + 7) * 0.05).astype(np.float32)
    out, d = refsub.suppress(y, np.zeros_like(y), SR)
    assert np.abs(out - y).max() < 1e-5

def test_beep_under_loud_echo_comes_back():
    rng = np.random.default_rng(1); n = 4 * SR
    t = np.arange(n) / SR
    # "agent speech" stand-in: harmonic buzz with a wandering pitch and syllable envelope
    f0 = 140 + 30 * np.sin(2 * np.pi * 0.7 * t)
    ph = 2 * np.pi * np.cumsum(f0) / SR
    ref = sum(np.sin(k * ph) / k for k in range(1, 20)) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t) ** 2)
    ref = (ref / np.sqrt(np.mean(ref ** 2)) * 0.1).astype(np.float32)
    beep = np.zeros(n, np.float32); a, b = int(2.0 * SR), int(2.5 * SR)
    beep[a:b] = 0.1 * np.sin(2 * np.pi * 1000 * t[a:b])
    d = int(0.1 * SR); echo = np.zeros(n, np.float32); echo[d:] = ref[:-d]
    y = beep + echo + (rng.standard_normal(n) * 1e-3).astype(np.float32)
    starts = lambda x: [e["t"] for e in detect.detect(x, SR) if e["type"] == "beep_start" and abs(e["t"] - 2.0) < 0.15]
    assert not starts(y)          # raw: the echo hides the beep
    out, dd = refsub.suppress(y, ref, SR, start=0.0)
    assert abs(dd - 0.1) < 0.01
    assert starts(out)

def test_streaming_zero_reference_is_identity_and_aligned():
    y = (np.random.default_rng(2).standard_normal(SR + 100) * 0.05).astype(np.float32)
    out = refsub.suppress_streaming(y, np.zeros_like(y), SR)
    assert len(out) == len(y) and np.abs(out - y)[400:-700].max() < 1e-5


def test_streaming_long_window_is_identity_without_reference_and_keeps_alignment():
    """win_ms=128 (2:17 run): with no reference the output equals the input, sample-aligned, same length."""
    import numpy as np
    from beeplab import refsub
    rng = np.random.default_rng(3)
    y = (0.05 * rng.standard_normal(16000 * 2)).astype(np.float32)
    for w in (40, 128):
        o = refsub.suppress_streaming(y, np.zeros_like(y), win_ms=w)
        assert len(o) == len(y)
        assert np.max(np.abs(o[4000:-4000] - y[4000:-4000])) < 1e-5
