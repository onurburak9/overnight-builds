import json
from pathlib import Path

from clipfactory import evaluate as E
from clipfactory import score as S

ROOT = Path(__file__).resolve().parents[1]


def _bench(tmp_path, sid="A"):
    src = ROOT / "results" / "v5" / sid
    d = tmp_path / sid
    d.mkdir()
    for f in ("transcript_rs.json", "truth.json"):
        (d / f).write_text((src / f).read_text())
    return tmp_path


def test_evaluate_flags_weights_tr_out(tmp_path):
    b = _bench(tmp_path)
    w = tmp_path / "w.json"
    w.write_text(json.dumps({"weights": S.TUNED_WEIGHTS}))
    summ = E.main([str(b), "A", "--tr", "transcript_rs.json", "--weights", str(w), "--out", "r.json"])
    doc = json.loads((b / "r.json").read_text())
    assert doc["transcript"] == "transcript_rs.json" and doc["weights"] == S.TUNED_WEIGHTS
    assert {"factory_text", "structure_only"} <= set(summ)
    assert 0 <= summ["factory_text"]["recall_iou50"] <= summ["factory_text"]["recall"] <= 1


def test_saved_v9_result_reproduces(tmp_path):
    """v9 (after the Dec 15 review changed HOOK/INVITE/REACTION): the saved v9 A row for the A+B unit weights
    must come out the same through the evaluate CLI. (The v5 saved files predate the regex fixes.)"""
    b = _bench(tmp_path)
    saved = json.loads((ROOT / "results" / "v9" / "v9eval.json").read_text())
    w = tmp_path / "w.json"
    w.write_text(json.dumps({"weights": saved["unit_ab"]}))
    E.main([str(b), "A", "--tr", "transcript_rs.json", "--weights", str(w), "--out", "r.json"])
    got = json.loads((b / "r.json").read_text())["per_stream"]["A"]["factory_text"]["hits"]
    assert f"{sum(got)}/{len(got)}" == saved["methods"]["unit relearned on A+B (v9 features)"]["per"]["A"]


def test_hook_needs_word_boundaries():
    from clipfactory import score as S
    for t in ("history", "bestseller", "Nevertheless", "storytelling"):
        assert not S.HOOK.search(t), t
    for t in ("the best part", "why?", "a story", "Never again"):
        assert S.HOOK.search(t), t


def test_sentences_keep_abbreviations():
    """v9.1: titles never end a sentence; an acronym or p.m. does when the next piece opens like a sentence."""
    from clipfactory.resegment import sentences
    assert sentences('I met Dr. Smith at 5 p.m. Then we left. The U.S. Army grew 3.5 percent. "Stop." Okay.') == [
        "I met Dr. Smith at 5 p.m.", "Then we left.", "The U.S. Army grew 3.5 percent.", '"Stop."', "Okay."]
    assert sentences("I lived in the U.S. We went home.") == ["I lived in the U.S.", "We went home."]
    assert sentences("I said no. No.") == ["I said no.", "No."]


def test_title_is_not_a_boundary():
    from clipfactory import score as S
    assert not S.is_boundary_after([{"text": "I met Mr."}, {"text": "Jones there."}], 0)
    assert S.is_boundary_after([{"text": "I met him."}, {"text": "Jones left."}], 0)


def test_noise_ratio_ignores_long_pauses():
    """A clean stream that is two thirds pauses with faint room noise must not switch noise-aware mode on."""
    import numpy as np
    from clipfactory import resegment as rs
    rng = np.random.default_rng(0)
    t = np.arange(rs.SR * 20) / rs.SR
    speech = (0.3 * np.sin(2 * np.pi * 220 * t) * (np.sin(2 * np.pi * 0.7 * t) > 0)).astype(np.float32)
    x = np.concatenate([speech, np.zeros(2 * len(speech), np.float32)]) + 1e-4 * rng.standard_normal(3 * len(speech)).astype(np.float32)
    assert rs.noise_ratio(x) < rs.AUTO_RATIO
    # v9.1 (second review): 6 s of speech in 60 s with audible room noise (0.002) used to read 0.92
    sp = speech[: rs.SR * 6]
    y = np.concatenate([sp, np.zeros(rs.SR * 54, np.float32)]) + 0.002 * rng.standard_normal(rs.SR * 60).astype(np.float32)
    assert rs.noise_ratio(y) < rs.AUTO_RATIO


def test_pagebuild_options(tmp_path, monkeypatch):
    import subprocess as sp
    from clipfactory import pagebuild as P
    b = _bench(tmp_path / "b" if (tmp_path / "b").mkdir() is None else tmp_path)
    for name in ("results_v5_rs_unit.json", "results_v5_rs_frozen.json", "results_v5_rs_unit_edges.json"):
        (b / name).write_text((ROOT / "results" / "v5" / name).read_text())
    monkeypatch.setattr(sp, "run", lambda *a, **k: None)  # no stream.wav here: skip the mp3 step
    site = tmp_path / "site"
    P.main([str(b), str(site), "A", "--tr", "transcript_rs.json", "--results", "results_v5_rs_unit.json",
            "--frozen", "results_v5_rs_frozen.json", "--edges", "results_v5_rs_unit_edges.json"])
    idx = json.loads((site / "data" / "index.json").read_text())
    assert idx["summary"] and idx["summary_frozen"] and idx["summary_edges"]
    d = json.loads((site / "data" / "A.json").read_text())
    assert d["weights"] == S.TUNED_WEIGHTS and d["frozen_weights"] == S.DEFAULT_WEIGHTS
    assert len(d["windows"][0]) == 4 + len(d["keys"])


def test_cli_noise_flag_reaches_run(monkeypatch):
    import clipfactory.__main__ as M
    seen = {}

    def fake_run(*a, **kw):
        seen.update(kw)
        return [], {}
    monkeypatch.setattr(M, "run", fake_run)
    M.main(["run", "x.wav", "--out", "o"])
    assert seen["noise"] == "auto"
    M.main(["run", "x.wav", "--out", "o", "--noise", "off"])
    assert seen["noise"] == "off"


def test_render_clamps_clip_end_to_duration(tmp_path):
    import numpy as np
    import soundfile as sf
    from clipfactory import render as R
    sf.write(tmp_path / "s.wav", np.zeros(16000 * 3, np.float32), 16000)
    segs = [{"start": 0.0, "end": 3.0, "text": "hello there."}]
    meta = R.render(tmp_path / "s.wav", segs, [{"start": 1.0, "end": 3.15, "i": 0, "j": 0}], tmp_path / "o", mp3=False, duration=3.0)
    assert meta[0]["end"] == 3.0


def test_paired_cluster_ci():
    from clipfactory.evaluate import paired_cluster_ci
    same = {"A": [True, False, True], "B": [False, True]}
    assert paired_cluster_ci(same, same) == (0.0, 0.0)
    better = {"A": [True, True, True], "B": [True, True]}
    worse = {"A": [False, False, False], "B": [False, False]}
    assert paired_cluster_ci(better, worse) == (1.0, 1.0)
    lo, hi = paired_cluster_ci({"A": [True] * 4, "B": [False] * 4}, {"A": [False] * 4, "B": [False] * 4})
    assert lo == 0.0 and hi == 1.0  # all the gain from one of two streams: the CI spans 0 to 1


def test_missing_transcript_is_an_error(tmp_path):
    import pytest
    from clipfactory import __main__ as M
    with pytest.raises(SystemExit, match="no such file"):
        M.run(tmp_path / "a.wav", tmp_path / "o", transcript_path=tmp_path / "nope.json")
