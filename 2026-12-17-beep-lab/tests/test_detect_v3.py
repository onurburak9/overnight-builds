"""v3 fixes (Dec 18 12:17 run): stale run quality, fast sweeps, double-counted short runs."""
import numpy as np
from beeplab import tones, phone, detect

SR = 16000

def starts(ev):
    return [e["t"] for e in ev if e["type"] == "beep_start"]

def chirp(f0, f1, d, amp=0.3):
    t = np.arange(int(SR * d)) / SR
    ph = 2 * np.pi * (f0 * t + (f1 - f0) * t ** 2 / (2 * d))
    return (amp * np.sin(ph)).astype(np.float32)

def test_short_beep_after_weak_tonal_run_is_found():
    """v2 kept the quality values of earlier tonal runs, so a weak run before a clean 90 ms beep blocked it."""
    rng = np.random.default_rng(7)
    weak = tones.sine(500, 0.08, SR) + 0.08 * rng.standard_normal(int(SR * 0.08)).astype(np.float32)
    x = np.concatenate([np.zeros(SR // 2, np.float32), weak, np.zeros(int(SR * 0.4), np.float32),
                        tones.sine(1150, 0.09, SR), np.zeros(SR // 2, np.float32)])
    y = phone.channel(x, SR, np.random.default_rng(8))
    t_beep = 0.5 + 0.08 + 0.4
    assert any(abs(s - t_beep) <= 0.15 for s in starts(detect.detect(y, SR)))

def test_fast_sweep_found():
    """783 -> 1062 Hz in 160 ms moves ~35 Hz per 20 ms frame, past the 25 Hz step."""
    x = np.concatenate([np.zeros(SR // 2, np.float32), chirp(783, 1062, 0.16), np.zeros(SR // 2, np.float32)])
    y = phone.channel(x, SR, np.random.default_rng(9))
    assert any(abs(s - 0.5) <= 0.15 for s in starts(detect.detect(y, SR)))
    assert starts(detect.detect(y, SR, sweep_rel=0.0)) == []   # the v3 sweep step is what finds it

def test_short_path_rejects_double_counted_runs():
    """Guard only: two close low peaks stay quiet. (It passes on v2 too, so it does not prove the q <= 1 cap; the cap is shown by the dev speech false triggers going 8 -> 0, see progress.md.)"""
    t = np.arange(int(SR * 0.07)) / SR
    x = (0.2 * np.sin(2 * np.pi * 420 * t) + 0.2 * np.sin(2 * np.pi * 520 * t)).astype(np.float32)
    x = np.concatenate([np.zeros(SR // 2, np.float32), x, np.zeros(SR // 2, np.float32)])
    y = phone.channel(x, SR, np.random.default_rng(10))
    det = detect.ToneDetector(sr=SR); qs = []
    for i in range(0, len(y) - det.n + 1, det.n):
        det.push(y[i:i + det.n]); qs.append(det.run_q[:] if det.run_q else None)
    assert starts(detect.detect(y, SR)) == []

import pytest

@pytest.mark.parametrize("f0,ratio,d", [(800, 1.5, 0.14), (1000, 1.5, 0.14), (1000, 1 / 1.5, 0.14), (1200, 1.5, 0.16), (600, 0.6, 0.15)])
def test_fast_chirps_found(f0, ratio, d):
    """v3.1 smeared-tone path: a 1.5x chirp in ~140 ms spreads over two bins per frame."""
    x = np.concatenate([np.zeros(SR // 2, np.float32), chirp(f0, f0 * ratio, d), np.zeros(SR // 2, np.float32)])
    y = phone.channel(x, SR, np.random.default_rng(9))
    assert any(abs(s - 0.5) <= 0.15 for s in starts(detect.detect(y, SR)))

@pytest.mark.parametrize("f0,f1", [(1500, 2250), (1400, 2100)])
def test_fast_high_chirp_found_by_wide_path(f0, f1):
    """v3.3: 1.5x chirps from ~1.4 kHz up in 140 ms smear over 3+ bins; the wide-band path (f >= 1 kHz) finds them."""
    x = np.concatenate([np.zeros(SR // 2, np.float32), chirp(f0, f1, 0.14), np.zeros(SR // 2, np.float32)])
    y = phone.channel(x, SR, np.random.default_rng(9))
    assert any(abs(s - 0.5) <= 0.15 for s in starts(detect.detect(y, SR)))
    assert starts(detect.detect(y, SR, wide_q=0.0)) == []     # v3.2 missed it

def test_very_fast_wide_chirp_is_a_known_limit():
    """1500 -> 3000 Hz in 200 ms: still missed (documented limit)."""
    x = np.concatenate([np.zeros(SR // 2, np.float32), chirp(1500, 3000, 0.2), np.zeros(SR // 2, np.float32)])
    y = phone.channel(x, SR, np.random.default_rng(9))
    assert starts(detect.detect(y, SR)) == []

def test_split_beep_end_is_kept():
    """v3.2: a beep cut by a 60 ms dropout chains into one beep; its final beep_end must survive detect()."""
    b = tones.sine(1000, 0.8, SR).copy(); i = int(SR * 0.3); b[i:i + int(SR * 0.06)] = 0
    x = np.concatenate([np.zeros(SR // 2, np.float32), b, np.zeros(SR // 2, np.float32)])
    ev = detect.detect(phone.channel(x, SR, np.random.default_rng(11)), SR)
    ends = [e for e in ev if e["type"] == "beep_end"]
    assert ends and abs(max(e["t"] for e in ends) - 1.3) <= 0.1

def test_beep_policy_waits_for_a_beep_that_started_before_fallback():
    from beeplab import policies
    phrases = [{"text": "leave a message", "t0": 1.0, "t1": 2.0}]
    ev = [{"type": "beep_start", "t": 5.3, "at": 5.4}, {"type": "beep_end", "t": 6.1, "at": 6.12, "start": 5.3}]
    assert policies.beep(phrases, ev, fallback=3.5) >= 6.1   # v1 fell back at 5.5, mid-beep

def test_v34_long_tone_no_tail_beep():
    """Review M1: a steady 2-3 s tone (or a fax CED 2100 Hz answer tone) must not give a beep at its tail."""
    import numpy as np
    from beeplab import detect
    sr = 16000
    for f, d in [(1000.0, 2.0), (1000.0, 2.5), (2100.0, 3.0)]:
        t = np.arange(int(sr * d)) / sr
        x = np.concatenate([np.zeros(sr // 2), 0.2 * np.sin(2 * np.pi * f * t), np.zeros(sr)]).astype(np.float32)
        ev = detect.detect(x, sr)
        assert not [e for e in ev if e["type"] == "beep_start"], (f, d, ev)
        raw = detect.detect(x, sr, raw=True)
        starts = [e for e in raw if e["type"] == "beep_start"]
        assert len(starts) <= 1, (f, d, starts)   # one start, then its cancel; no re-arm
    old = detect.detect(np.concatenate([np.zeros(sr // 2), 0.2 * np.sin(2 * np.pi * 1000.0 * np.arange(2 * sr) / sr), np.zeros(sr)]).astype(np.float32), sr, latch=False)
    assert [e for e in old if e["type"] == "beep_start"], "v3.3 behaviour (re-arm) should still reproduce with latch=False"
