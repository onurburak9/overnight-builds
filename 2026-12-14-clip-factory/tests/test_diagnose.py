import json
import shutil
from pathlib import Path

from clipfactory import diagnose as G
from clipfactory import evaluate as E
from clipfactory import score as S

ROOT = Path(__file__).resolve().parent.parent


def _segs(spec):
    # spec: list of (start, end, text)
    return [{"start": a, "end": b, "text": t, "rms": 0.1, "rate": 3.0} for a, b, t in spec]


def _scored(segs, w):
    wins = S.featurize(segs, S.make_windows(segs, 10, 40))
    S.score(wins, w)
    return wins


def test_miss_kinds_outranked_and_edges():
    segs = _segs([(0, 12, "First long part about the warehouse fire."), (12.5, 24, "Second part, numbers and names."),
                  (25, 37, "Third bit about nothing much."), (38, 50, "Fourth bit, a story about Mars.")])
    w = {"length": 0.1}
    wins = _scored(segs, w)
    picks = S.pick(wins, 1)
    # a label that the single pick overlaps but with low IoU -> edges; one far away -> outranked
    p = picks[0]
    near = {"start": p["end"] - 2, "end": p["end"] + 20}
    far_side = {"start": 0, "end": 12} if p["start"] > 20 else {"start": 38, "end": 50}
    out = G.explain_misses(wins, picks, [near, far_side], w)
    kinds = {round(m["start"]): m["kind"] for m in out}
    assert kinds[round(near["start"])] == "edges"
    assert kinds[round(far_side["start"])] in ("outranked", "no_window")


def test_no_window_kind():
    segs = _segs([(0, 12, "One."), (12.5, 24, "Two."), (25, 37, "Three.")])
    w = {"length": 0.1}
    wins = _scored(segs, w)
    picks = S.pick(wins, 1)
    tiny = {"start": 100, "end": 101}  # nothing near it at all
    out = G.explain_misses(wins, picks, [tiny], w)
    assert out[0]["kind"] == "no_window"


def test_budget_is_monotone_and_reaches_all():
    segs = _segs([(i * 13, i * 13 + 12, f"Part {i} about topic {i}.") for i in range(8)])
    wins = _scored(segs, {"length": 0.1})
    labels = [{"start": 0, "end": 25}, {"start": 52, "end": 77}]
    r = G.recall_at_budget(wins, labels, [1, 2, 4, 8])
    vals = [r[k] for k in (1, 2, 4, 8)]
    assert vals == sorted(vals) or max(vals) == len(labels)
    assert all(v <= len(labels) for v in vals)


def test_saved_v6_diagnosis_reproduces(tmp_path):
    """On the saved v5 transcripts with v6 weights: 8 misses at one clip per label, all ranking misses."""
    for sid in "ABCD":
        (tmp_path / sid).mkdir()
        for f in ("transcript_rs.json", "truth.json"):
            shutil.copy(ROOT / "results/v5" / sid / f, tmp_path / sid / f)
    rep = G.main([str(tmp_path), "--weights", str(ROOT / "results/v5/v6_weights.json"), "--out", "d.json"])
    misses = [m for st in rep["streams"].values() for m in st["misses"]]
    assert len(misses) == 8
    assert {m["kind"] for m in misses} == {"outranked"}
    curve = rep["budget_curve"]
    assert curve["1.0"]["tuned"] == 22 and curve["1.0"]["labels"] == 30
    assert curve["2.0"]["structure"] == 30
    assert json.loads((tmp_path / "d.json").read_text())["budget_curve"]["3.0"]["tuned"] == 30
    _ = E


def test_pagebuild_add_budget(tmp_path):
    from clipfactory import pagebuild as P
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "index.json").write_text(json.dumps({"streams": []}))
    diag = {"budget_curve": {"1.0": {"tuned": 3, "structure": 2, "random": 1.5, "labels": 4}},
            "streams": {"X": {"misses": [{"kind": "outranked"}, {"kind": "edges"}]}}}
    (tmp_path / "diag.json").write_text(json.dumps(diag))
    b = P.main(["--budget", str(tmp_path / "diag.json"), str(tmp_path)])
    assert b["miss_kinds"] == {"outranked": 1, "edges": 1}
    assert json.loads((tmp_path / "data" / "index.json").read_text())["budget"]["curve"]["1.0"]["tuned"] == 3
