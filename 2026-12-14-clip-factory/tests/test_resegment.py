import numpy as np

from clipfactory import resegment as R

SR = 16000


def _audio(spans, total):
    x = np.zeros(int(total * SR), dtype=np.float32)
    for s, e in spans:
        t = np.arange(int(s * SR), int(e * SR))
        x[t] = 0.3 * np.sin(2 * np.pi * 220 * t / SR)
    return x


def test_sentences_split_on_capital_only():
    assert R.sentences("Hello there. And then it broke! ok. 3 more?") == ["Hello there.", "And then it broke! ok.", "3 more?"]


def test_split_snaps_to_gap():
    # two sentences: 0-4 s speech, 0.4 s gap, 4.4-6 s speech; text lengths would put the estimate at ~4.5 s
    x = _audio([(0.0, 4.0), (4.4, 6.0)], 7)
    seg = {"start": 0.0, "end": 6.0, "text": "This is a fairly long first sentence here. Short one.", "rms": 0.2, "rate": 2}
    out = R.split_segment(seg, x)
    assert len(out) == 2
    assert 3.95 <= out[0]["end"] <= 4.45 and 3.95 <= out[1]["start"] <= 4.45
    assert out[1]["text"] == "Short one."


def test_no_quiet_frame_keeps_sentences_joined():
    x = _audio([(0.0, 6.0)], 7)
    seg = {"start": 0.0, "end": 6.0, "text": "One sentence here. Another one there.", "rms": 0.2, "rate": 2}
    out = R.split_segment(seg, x)
    assert len(out) == 1 and out[0]["text"] == seg["text"]


def test_single_sentence_untouched():
    x = _audio([(0.0, 3.0)], 4)
    seg = {"start": 0.0, "end": 3.0, "text": "Just one.", "rms": 0.2, "rate": 1}
    assert R.split_segment(seg, x) == [seg]


def test_tiny_segment_and_quotes():
    x = _audio([(0.0, 0.1)], 1)
    seg = {"start": 0.0, "end": 0.1, "text": "Hi. Yo.", "rms": 0.1, "rate": 1}
    assert R.split_segment(seg, x) == [seg]  # fewer than 4 frames: untouched
    assert R.sentences('He said "stop." Then "go!" Fine.') == ['He said "stop."', 'Then "go!"', 'Fine.']


def test_resegment_keeps_order_and_coverage():
    x = _audio([(0.0, 3.0), (3.5, 6.0), (6.4, 9.0)], 10)
    tr = {"segments": [{"start": 0.0, "end": 9.0, "text": "First part is here now. Second part follows it. Third.", "rms": .2, "rate": 2}]}
    segs = R.resegment(tr, x)["segments"]
    assert segs[0]["start"] == 0.0 and segs[-1]["end"] == 9.0
    assert all(a["end"] <= b["start"] for a, b in zip(segs, segs[1:]))
    assert " ".join(s["text"] for s in segs) == tr["segments"][0]["text"]


def test_noise_aware_split_finds_pauses_under_steady_noise():
    import numpy as np
    from clipfactory import resegment as R
    sr = R.SR
    rng = np.random.default_rng(0)
    t = np.arange(int(6 * sr)) / sr
    speech = 0.3 * np.sin(2 * np.pi * 200 * t)
    speech[int(2.9 * sr):int(3.1 * sr)] = 0  # a 0.2 s pause between two sentences
    x = (speech + 0.03 * rng.standard_normal(len(t))).astype(np.float32)  # steady noise, ~20 dB below
    seg = {"start": 0.0, "end": 6.0, "text": "First sentence is here. Second sentence is here."}
    assert len(R.split_segment(seg, x)) == 1  # old rule: the pause is not 5% of the median level
    floor = R.noise_floor(x)
    parts = R.split_segment(seg, x, floor=floor)
    assert len(parts) == 2 and abs(parts[0]["end"] - 3.0) < 0.15
    clean = speech.astype(np.float32)
    clean[: int(2 * sr)] = 0  # real streams pause often; with >5% silent frames the floor is ~0
    assert R.noise_floor(clean) < 1e-3  # clean audio: floor ~0, so the old rule is unchanged


def test_noise_ratio_auto_switch():
    import numpy as np
    from clipfactory import resegment as rs
    rng = np.random.default_rng(0)
    sr = rs.SR
    t = np.arange(sr * 6) / sr
    speech = 0.3 * np.sin(2 * np.pi * 200 * t) * (np.sin(2 * np.pi * 0.5 * t) > -0.6)  # talk with real pauses
    clean = speech.astype(np.float32)
    noisy = (speech + 0.08 * rng.standard_normal(len(t))).astype(np.float32)
    assert rs.noise_ratio(clean) < rs.AUTO_RATIO <= rs.noise_ratio(noisy)
    tr = {"segments": [{"start": 0.0, "end": 6.0, "text": "One. Two. Three."}]}
    assert rs.resegment(tr, clean, noise_aware="auto")["noise_aware"] is False
    assert rs.resegment(tr, noisy, noise_aware="auto")["noise_aware"] is True
    assert rs.noise_ratio(np.zeros(0, dtype=np.float32)) == 0.0


def test_hold_needs_a_full_quiet_run():
    import numpy as np
    from clipfactory import resegment as rs
    sr = rs.SR
    loud = 0.3 * np.ones(int(sr * 1.5), dtype=np.float32)
    breath = np.zeros(int(sr * 0.05), dtype=np.float32)   # one quiet frame: a breath
    pause = np.zeros(int(sr * 0.3), dtype=np.float32)     # a real pause
    seg = {"start": 0.0, "end": None, "text": "First one here. Second one here. Third one here."}
    x = np.concatenate([loud, breath, loud, pause, loud])
    seg["end"] = len(x) / sr
    one = rs.split_segment(seg, x, hold=1)
    two = rs.split_segment(seg, x, hold=2)
    assert len(one) == 3          # the breath counts as a pause with single frames
    assert len(two) == 2          # with hold=2 only the real pause splits
    assert abs(two[0]["end"] - (3.05 + 0.15)) < 0.3


def test_edge_check_numbers_abbrev_and_repeats():
    """v9 review fixes in edges.joined_keeps_break."""
    from clipfactory.edges import joined_keeps_break as j
    assert j("it grew 3.5 million users.", "it grew 3.") is False          # decimal, not a stop
    assert j("we moved to the U.S. last year", "we moved to the U.S.") is False  # abbreviation
    assert j("we said no, then we said no.", "we said no.") is False      # nearest match, not the last
    assert j("big numbers. And then", "big numbers.") is True
    assert j("big numbers, and then more", "big numbers.") is False
    assert j("something else entirely", "big numbers.") is None
    assert j("Well, I love it. I love it so much", "Um, uh, well, I love it.") is True  # fillers dropped in the joint decode
    assert j("we met at 5 p.m. Then we left", "we met at 5 p.m.") is True
    assert j("I met mr. jones there", "I met mr.") is False
