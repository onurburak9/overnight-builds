import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handoff.brief import evaluate, make_brief, score, summary  # noqa: E402
from handoff.calls import HELDOUT, dev_calls_v2, heldout_calls_v2, make_call_v2  # noqa: E402


def test_v2_deterministic():
    assert make_call_v2(3, HELDOUT, 0.15).turns == make_call_v2(3, HELDOUT, 0.15).turns


def test_v2_name_not_always_first():
    firsts = [c.turns[0][1] for c in dev_calls_v2(100)]
    assert sum(c.facts["name"] in t for c, t in zip(dev_calls_v2(100), firsts)) < 90


def test_v2_noise_free_dev_plants_facts():
    for c in dev_calls_v2(50):
        text = " ".join(t for w, t in c.turns if w == "caller")
        for k in ("name", "issue", "tried", "wants", "date"):
            assert c.facts[k] in text


def test_fuzzy_tolerates_one_dropped_word():
    c = dev_calls_v2(1)[0]
    words = c.facts["issue"].split()
    if len(words) >= 4:
        brief = " ".join(words[:-1])
        assert score(c, brief, fuzzy=0.75)["carried"]["issue"]
        assert not score(c, brief)["carried"]["issue"]


def test_v2_results_are_not_all_zero_or_one():
    ev = evaluate(heldout_calls_v2(300), fuzzy=0.75)
    full = summary(ev["full"])["all_facts"][0]
    assert 0.5 < full < 0.99
