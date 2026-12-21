"""Dec 15 4:17 AM: --weights ab|structure, the two alternatives in the open default-weights decision."""
import json
from pathlib import Path

import pytest

from clipfactory import evaluate as E
from clipfactory import score as S

ROOT = Path(__file__).resolve().parents[1]


def test_ab_is_tuned_without_the_ad_read_penalty():
    assert S.TUNED_WEIGHTS["housekeeping"] == -0.1 and S.AB_WEIGHTS["housekeeping"] == 0.0
    assert {k: v for k, v in S.AB_WEIGHTS.items() if k != "housekeeping"} == \
        {k: v for k, v in S.TUNED_WEIGHTS.items() if k != "housekeeping"}
    saved = json.loads((ROOT / "results/v9/unit_ab_v9.json").read_text())
    saved = saved.get("weights", saved)
    for k in set(saved) | set(S.AB_WEIGHTS):
        assert S.AB_WEIGHTS.get(k, 0.0) == pytest.approx(saved.get(k, 0.0)), k


def test_structure_uses_no_words():
    nz = {k for k, v in S.STRUCTURE_WEIGHTS.items() if v}
    assert nz == {"length", "sustained"}


def test_rank_accepts_names():
    texts = ["So tell us the story about the outage.", "We shipped on a Friday and every caller got cut off.",
             "Nobody slept that weekend.", "The fix was one line in the turn detector.", "That's incredible.",
             "Okay, cool. Next question from the chat."]
    segs, t = [], 0.0
    for n in range(4):
        for x in texts:
            segs.append({"start": t, "end": t + 6.0, "text": x, "rms": 0.05 + 0.01 * n, "rate": 3.0})
            t += 6.5
    for name in ("tuned", "ab", "structure", "frozen", None):
        wins, chosen = S.rank(segs, k=1, weights=name)
        assert wins and len(chosen) == 1
    with pytest.raises(KeyError):
        S.rank(segs, k=1, weights="nope")


def test_cli_weights_flag_reaches_run(monkeypatch):
    import clipfactory.__main__ as M
    seen = {}

    def fake_run(*a, **kw):
        seen.update(kw)
        return [], {}
    monkeypatch.setattr(M, "run", fake_run)
    M.main(["run", "x.wav", "--out", "o"])
    assert seen["weights"] is None  # tuned stays the default until the default is decided
    for name in ("ab", "structure", "frozen"):
        M.main(["run", "x.wav", "--out", "o", "--weights", name])
        assert seen["weights"] == name


@pytest.mark.skipif(not (ROOT / "results/v10/A/transcript_rs.json").exists(), reason="v10 transcripts not pulled")
def test_v10_hits_per_named_weights():
    want = {"tuned": 20, "ab": 19, "structure": 16, "frozen": 10}
    for name, n in want.items():
        tot = 0
        for sid in "ABCD":
            d = ROOT / "results/v10" / sid
            segs = json.loads((d / "transcript_rs.json").read_text())["segments"]
            labels = json.loads((d / "truth.json").read_text())["highlights"]
            _, chosen = S.rank(segs, k=len(labels), weights=None if name == "tuned" else name)
            tot += sum(E.hits(chosen, labels))
        assert tot == n, name
