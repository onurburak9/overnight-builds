import json
import math

import pytest

from clipfactory import score as S
from clipfactory import evaluate as E


def segs_from(spec):
    """spec: list of (start, end, text)."""
    return [{"start": s, "end": e, "text": t, "rms": 0.1, "rate": 2.5} for s, e, t in spec]


def regular_segments(n=30, dur=6.0, gap=0.5):
    out, t = [], 0.5
    for i in range(n):
        out.append((t, t + dur, f"Sentence number {i} about latency budgets and Pipecat."))
        t += dur + gap
    return segs_from(out)


def test_windows_respect_length_limits():
    segs = regular_segments()
    wins = S.make_windows(segs, 15, 60)
    assert wins
    for w in wins:
        d = segs[w["j"]]["end"] - segs[w["i"]]["start"]
        assert 15 <= d <= 60


def test_windows_never_reach_into_neighbour_segments():
    segs = regular_segments()
    for w in S.make_windows(segs):
        if w["i"] > 0:
            assert w["start"] >= segs[w["i"] - 1]["end"]
        if w["j"] + 1 < len(segs):
            assert w["end"] <= segs[w["j"] + 1]["start"]


def test_window_padding_is_at_most_half_the_gap():
    segs = segs_from([(0.0, 10.0, "A."), (10.1, 20.0, "B."), (20.1, 30.0, "C.")])
    w = [w for w in S.make_windows(segs, 5, 60) if w["i"] == 1 and w["j"] == 1][0]
    assert w["start"] == pytest.approx(10.05)
    assert w["end"] == pytest.approx(20.05)


def test_pick_is_non_overlapping_with_gap():
    segs = regular_segments()
    wins = S.featurize(segs, S.make_windows(segs))
    S.score(wins)
    chosen = S.pick(wins, 6, min_gap=3.0)
    for a, b in zip(chosen, chosen[1:]):
        assert b["start"] >= a["end"] + 3.0


def test_pick_returns_fewer_when_stream_is_short():
    segs = regular_segments(n=4)
    wins = S.featurize(segs, S.make_windows(segs))
    S.score(wins)
    assert len(S.pick(wins, 10)) <= 2


def test_weak_start_lowers_complete():
    segs = segs_from([(0, 20, "And so that was the end of the whole long story."), (21, 41, "Latency is the product.")])
    wins = S.featurize(segs, S.make_windows(segs, 15, 25))
    by_i = {w["i"]: w for w in wins}
    assert by_i[0]["raw"]["complete"] < by_i[1]["raw"]["complete"]


def test_housekeeping_detected():
    segs = segs_from([(0, 20, "Let me share my screen, can you see me?"), (21, 41, "We cut first-token latency in half.")])
    wins = S.featurize(segs, S.make_windows(segs, 15, 25))
    by_i = {w["i"]: w for w in wins}
    assert by_i[0]["raw"]["housekeeping"] >= 1
    assert by_i[1]["raw"]["housekeeping"] == 0


def test_filler_lowers_density():
    segs = segs_from([(0, 20, "Yeah, um, right, like, you know, yeah, okay, um."),
                      (21, 41, "Streaming transcripts let the planner start before users finish speaking.")])
    wins = S.featurize(segs, S.make_windows(segs, 15, 25))
    by_i = {w["i"]: w for w in wins}
    assert by_i[0]["raw"]["density"] < by_i[1]["raw"]["density"]


def test_percentile_norm_bounds_and_ties():
    v = S._percentile_norm([3, 1, 3, 2])
    assert min(v) == 0 and max(v) == 1 and v[0] == v[2]
    assert S._percentile_norm([5, 5]) == [0.0, 0.0]


def test_text_mode_ignores_audio_features():
    segs = regular_segments()
    wins = S.featurize(segs, S.make_windows(segs))
    S.score(wins, mode="text")
    a = [w["score"] for w in wins]
    for w in wins:
        w["f"]["loudness"] = 1.0
    S.score(wins, mode="text")
    assert a == [w["score"] for w in wins]


def test_zero_weights_give_zero_scores():
    segs = regular_segments()
    wins = S.featurize(segs, S.make_windows(segs))
    S.score(wins, weights={k: 0 for k in S.DEFAULT_WEIGHTS})
    assert all(w["score"] == 0 for w in wins)


def test_iou():
    assert E.iou({"start": 0, "end": 10}, {"start": 5, "end": 15}) == pytest.approx(5 / 15)
    assert E.iou({"start": 0, "end": 1}, {"start": 2, "end": 3}) == 0


def test_hits_one_to_one():
    labels = [{"start": 0, "end": 10}, {"start": 0.5, "end": 10.5}]
    clips = [{"start": 0, "end": 10}]
    assert sum(E.hits(clips, labels)) == 1


def test_long_clip_does_not_hit_short_label():
    # a 60 s clip covering a 15 s label fully has IoU 0.25 < 0.3
    assert E.hits([{"start": 0, "end": 60}], [{"start": 20, "end": 35}]) == [False]


def test_precision_counts_union_once():
    labels = [{"start": 0, "end": 10}, {"start": 5, "end": 15}]
    assert E.precision([{"start": 0, "end": 20}], labels) == pytest.approx(15 / 20)


def test_boundary_violation_detected():
    lines = [{"start": 1, "end": 5}, {"start": 6, "end": 9}]
    assert E.boundary_violations([{"start": 5.5, "end": 9.2}], lines) == 0
    assert E.boundary_violations([{"start": 3.0, "end": 9.2}], lines) == 1


def test_wer():
    assert E.wer("the cat sat", "the cat sat") == 0
    assert E.wer("the cat sat", "the bat sat") == pytest.approx(1 / 3)
    assert E.wer("a b", "") == 1


def test_bootstrap_ci_contains_mean():
    flags = [True] * 6 + [False] * 4
    lo, hi = E.bootstrap_ci(flags)
    assert lo <= 0.6 <= hi


def test_random_baseline_length_matched():
    segs = regular_segments(n=60)
    wins = S.make_windows(segs)
    picks = E.random_baseline(wins, [30.0, 30.0, 30.0], seed=1)
    assert len(picks) == 3
    assert all(abs((p["end"] - p["start"]) - 30) <= 4 for p in picks)


def test_windows_only_start_and_end_at_sentence_ends():
    segs = segs_from([(0, 8, "First thought ends here."), (8.3, 16, "Second one keeps going and"),
                      (16.2, 24, "finishes here."), (24.4, 32, "Third thought."), (32.5, 40, "Fourth thought.")])
    wins = S.make_windows(segs, 10, 40)
    assert wins
    for w in wins:
        assert S.ends_sentence(segs[w["j"]]["text"])
        assert w["i"] == 0 or S.ends_sentence(segs[w["i"] - 1]["text"])
    assert not any(w["i"] == 2 for w in wins)  # would start mid-sentence


def test_ends_sentence():
    assert S.ends_sentence("Done.") and S.ends_sentence('He said "no."') and S.ends_sentence("Why? ")
    assert not S.ends_sentence("and then")


def test_label_parsing_formats():
    from clipfactory.label import parse_labels
    labs = parse_labels("3:10-3:42  outage story\n612-650\n# comment\n1:02:03-1:02:30 late one\nnot a line")
    assert [(l["start"], l["end"]) for l in labs] == [(190, 222), (612, 650), (3723, 3750)]
    assert labs[0]["note"] == "outage story"


def test_label_rejects_reversed_range():
    from clipfactory.label import parse_labels
    with pytest.raises(ValueError):
        parse_labels("50-40")


def test_label_report_counts():
    from clipfactory.label import report
    out = report([{"start": 0, "end": 30}], [{"start": 2, "end": 28, "note": "a"}, {"start": 100, "end": 120, "note": "b"}])
    assert "recall 1/2" in out and "FOUND" in out and "missed" in out


def test_lowercase_continuation_is_not_a_boundary():
    segs = segs_from([(0, 8, "It was a system two people understood."), (8.3, 16, "and one of them left the company that same spring."),
                      (16.4, 30, "Then we rewrote it.")])
    assert not S.is_boundary_after(segs, 0)
    assert S.is_boundary_after(segs, 1)
    assert all(w["i"] != 1 for w in S.make_windows(segs, 5, 40))


def test_merge_close_joins_short_pauses_only():
    from clipfactory.ingest import merge_close
    segs = [(0, 5), (5.2, 9), (10, 14), (14.1, 40)]
    assert merge_close(segs, 0.3, 25) == [(0, 9), (10, 14), (14.1, 40)]


def test_short_subordinate_fragment_is_not_a_boundary():
    assert S.looks_like_fragment("We tried it. When we designed the jobs table.")
    assert S.looks_like_fragment("and the obligatory bit.")
    assert not S.looks_like_fragment("When we designed the jobs table we gave each job its own retry strategy.")
    assert not S.looks_like_fragment("That was the fix.")


def test_housekeeping_does_not_fire_on_one_second():
    assert not S.HOUSEKEEPING.search("we waited one second of silence before replying")
    assert S.HOUSEKEEPING.search("hang on, one sec, my mic")


def test_label_cli_usage(capsys):
    from clipfactory import label as L
    assert L.main(["-h"]) == 0
    assert "usage" in capsys.readouterr().out
    assert L.main([]) == 2
    assert L.parse_labels("1:05-1:40 the hot sauce story") == [{"start": 65.0, "end": 100.0, "note": "the hot sauce story"}]
