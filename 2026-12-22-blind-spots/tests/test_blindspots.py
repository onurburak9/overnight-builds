import json, sys
from pathlib import Path
import pytest
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from blindspots.calls import CALLS, WANT
from blindspots.checks import mirror, run_all, tools
from blindspots.phone import Backend, seconds, spoken
from blindspots.run import load, run_call

BUGS = [b for g in ("real", "invented", "organic") for b in json.loads((ROOT / f"bugs/{g}.json").read_text())]

@pytest.mark.parametrize("name", CALLS)
def test_clean_agent_passes_every_rule_check(name):
    assert not {k: v for k, v in run_all(run_call(CALLS[name]), CALLS[name]).items() if v}

@pytest.mark.parametrize("bug", BUGS, ids=lambda b: b["id"])
def test_bug_edits_match_once_and_load(bug):
    load(bug["edits"])

def test_same_call_twice_is_identical():
    a, b = run_call(CALLS["barge_in"]), run_call(CALLS["barge_in"])
    assert a["events"] == b["events"] and a["records"] == b["records"]

def test_heard_words_come_from_played_audio():
    r = run_call(CALLS["barge_code"])
    cut = next(i for i, e in enumerate(r["events"]) if e["kind"] == "cut")
    before = " ".join(e["word"] for e in r["events"][:cut] if e["kind"] == "agent_word")
    assert "Your code is" in before and "insurance" not in before

def test_marks_are_read_aloud_and_lone_dots_are_a_pause():
    assert spoken("**Tuesday**,")[0] == "asterisk"
    assert spoken("j o . l") == ["j", "o", "", "l"]
    assert seconds("") > 0

def test_progress_update_is_not_a_second_booking():
    r = run_call(CALLS["slow_book"])
    assert sum(h.get("name") == "book" and h["type"] == "call" for h in r["history"]) == 2
    assert tools(r, CALLS["slow_book"]) == [] and r["records"] == [WANT]

def test_mirror_sees_unspoken_and_repeated_words():
    ev = [{"kind": "agent_word", "word": w, "full": True} for w in "you are booked".split()]
    h = lambda t: {"history": [{"type": "assistant", "text": t}], "events": ev}
    assert mirror(h("You are booked."), {}) == []
    assert mirror(h("You are booked. Your code is K 4 1."), {})
    assert mirror(h("booked"), {}) == []  # two words is within the slack

def test_slow_tool_without_update_leaves_the_caller_in_silence():
    bug = next(b for b in BUGS if b["id"] == "silent_slow_tool")
    found = run_all(run_call(CALLS["slow_hello"], edits=bug["edits"]), CALLS["slow_hello"])
    assert any("dead air" in x for x in found["clock"])

def test_reading_the_last_item_answers_the_system_note():
    bug = next(b for b in BUGS if b["id"] == "reads_last_item")
    said = " ".join(h["text"] for h in run_call(CALLS["barge_in"], edits=bug["edits"])["history"] if h["type"] == "assistant")
    assert "Sorry, I have" in said

def test_results_and_page_data_agree():
    R = {b["id"]: b for b in json.loads((ROOT / "results.json").read_text())["bugs"]}
    for b in json.loads((ROOT / "data.json").read_text())["bugs"]:
        assert b["layers"] == R[b["id"]]["layers"] and b["reached"] == R[b["id"]]["reached"]
