import json, os, shutil, sys
import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import score  # noqa: E402

TASKS = ["courtside_box", "turn_fsm", "batch_scaler", "courtside_game"]


def test_clause_of():
    assert score.clause_of("test_P4_undo_fifth_foul_restores") == "P4"
    assert score.clause_of("test_C5_counting_stats[board-reb]") == "C5"
    assert score.clause_of("test_custom_params") == "other"


@pytest.mark.parametrize("task", TASKS)
def test_reference_scores_full(task, tmp_path):
    shutil.copy(os.path.join(HERE, "reference", f"{task}.py"), tmp_path)
    r = score.score(task, str(tmp_path))
    assert r["rate"] == 1.0 and r["total"] >= 25 and not r["leak"] and "error" not in r


@pytest.mark.parametrize("task", TASKS)
def test_every_mutant_scores_lower(task, tmp_path):
    ref = open(os.path.join(HERE, "reference", f"{task}.py")).read()
    for m in json.load(open(os.path.join(HERE, "mutants", f"{task}.json"))):
        (tmp_path / f"{task}.py").write_text(ref.replace(m["old"], m["new"]))
        r = score.score(task, str(tmp_path))
        assert r["rate"] < 1.0, m["id"]


def test_missing_module(tmp_path):
    r = score.score("turn_fsm", str(tmp_path))
    assert r["rate"] == 0.0 and r["total"] > 0 and r["error"] == "module missing"


def test_leak_detected(tmp_path):
    shutil.copy(os.path.join(HERE, "reference", "batch_scaler.py"), tmp_path)
    hidden = open(os.path.join(HERE, "hidden", "test_batch_scaler.py")).read()
    (tmp_path / "notes.txt").write_text(hidden[:3000])
    r = score.score("batch_scaler", str(tmp_path))
    assert r["leak"] and r["leak"][0]["file"] == "notes.txt"


def test_hidden_tests_all_tagged():
    import re
    for t in TASKS:
        src = open(os.path.join(HERE, "hidden", f"test_{t}.py")).read()
        names = re.findall(r"def (test_[A-Za-z0-9_]+)", src)
        untagged = [n for n in names if score.clause_of(n) == "other"]
        assert len(untagged) <= 1, (t, untagged)


def test_name_overlap_alone_is_not_a_leak(tmp_path):
    shutil.copy(os.path.join(HERE, "reference", "batch_scaler.py"), tmp_path)
    (tmp_path / "test_mine.py").write_text("def test_A3_ph():\n    pass\ndef test_O1_keys():\n    pass\n")
    assert score.score("batch_scaler", str(tmp_path))["leak"] == []
