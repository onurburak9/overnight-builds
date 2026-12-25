import numpy as np, pytest
from beeplab import tones, phone, detect
from beeplab.tones_heldout import heldout_beep

SR = 16000

def pad(x, pre=0.5, post=0.5):
    return np.concatenate([np.zeros(int(SR * pre), np.float32), x, np.zeros(int(SR * post), np.float32)])

def starts(ev):
    return [e["t"] for e in ev if e["type"] == "beep_start"]

@pytest.mark.parametrize("f", [440, 700, 1000, 1400, 2000])
@pytest.mark.parametrize("d", [0.15, 0.5, 1.0])
def test_pure_beep_found_with_onset(f, d):
    rng = np.random.default_rng(1)
    y = phone.channel(pad(tones.sine(f, d, SR)), SR, rng)
    s = starts(detect.detect(y, SR))
    assert len(s) == 1 and abs(s[0] - 0.5) <= 0.15

@pytest.mark.parametrize("make", ["dtmf", "ring_us", "ring_uk"])
def test_known_tones_are_not_beeps(make):
    x = {"dtmf": lambda: tones.dtmf("5551234#", SR), "ring_us": lambda: tones.ringback_us(SR, 1),
         "ring_uk": lambda: tones.ringback_uk(SR, 2)}[make]()
    y = phone.channel(pad(x), SR, np.random.default_rng(2))
    assert starts(detect.detect(y, SR)) == []

def test_silence_and_noise_quiet():
    rng = np.random.default_rng(3)
    y = phone.channel(np.zeros(SR * 5, np.float32), SR, rng, noise_db=-35)
    assert detect.detect(y, SR) == []

def test_sit_detected():
    for v in range(3):
        y = phone.channel(pad(tones.sit(SR, v)), SR, np.random.default_rng(v))
        assert any(e["type"] == "sit" for e in detect.detect(y, SR))

def test_beep_is_not_sit():
    y = phone.channel(pad(tones.sine(1000, 0.4, SR)), SR, np.random.default_rng(4))
    assert not any(e["type"] == "sit" for e in detect.detect(y, SR))

def test_frame_api_rejects_wrong_size():
    det = detect.ToneDetector(sr=SR)
    with pytest.raises(AssertionError):
        det.push(np.zeros(100, np.float32))

def test_works_at_8k_and_48k():
    for sr in (8000, 48000):
        x = np.concatenate([np.zeros(sr // 2, np.float32), tones.sine(1000, 0.4, sr), np.zeros(sr // 2, np.float32)])
        s = starts(detect.detect(x, sr))
        assert len(s) == 1 and abs(s[0] - 0.5) <= 0.1

def test_heldout_synth_is_deterministic():
    a, ma = heldout_beep(np.random.default_rng(7), SR)
    b, mb = heldout_beep(np.random.default_rng(7), SR)
    assert ma == mb and np.array_equal(a, b)

def test_v2_dual_tone_found():
    y = phone.channel(pad(tones.dual(700, 1050, 0.4, SR)), SR, np.random.default_rng(5))
    s = starts(detect.detect(y, SR))
    assert len(s) == 1 and abs(s[0] - 0.5) <= 0.15

def test_v2_train_of_short_pieces_is_one_beep():
    g = np.zeros(int(SR * 0.06), np.float32)
    x = np.concatenate([tones.sine(1000, 0.1, SR), g, tones.sine(1000, 0.1, SR), g, tones.sine(1000, 0.1, SR)])
    y = phone.channel(pad(x), SR, np.random.default_rng(6))
    s = starts(detect.detect(y, SR))
    assert len(s) >= 1 and abs(s[0] - 0.5) <= 0.15

def test_v2_slow_sweep_found():
    t = np.arange(int(SR * 0.6)) / SR
    x = (0.3 * np.sin(2 * np.pi * (800 * t + 300 * t ** 2 / 1.2))).astype(np.float32)
    y = phone.channel(pad(x), SR, np.random.default_rng(7))
    assert len(starts(detect.detect(y, SR))) >= 1

def test_hold_music_quiet():
    y = phone.channel(tones.hold_music(SR, 20, np.random.default_rng(8)), SR, np.random.default_rng(8))
    assert starts(detect.detect(y, SR)) == []
