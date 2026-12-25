import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handoff.brief import extract_card, make_brief, score, summary, evaluate, bootstrap_ci  # noqa: E402
from handoff.calls import DEV, HELDOUT, dev_calls, heldout_calls, make_call  # noqa: E402


def test_calls_are_deterministic():
    assert make_call(5, DEV).turns == make_call(5, DEV).turns


def test_banks_do_not_overlap():
    for k in DEV:
        assert not set(DEV[k]) & set(HELDOUT[k]), k


def test_every_call_plants_all_facts_in_caller_turns():
    for c in dev_calls(50) + heldout_calls(50):
        text = " ".join(t for w, t in c.turns if w == "caller")
        for k in ("name", "issue", "tried", "wants", "date"):
            assert c.facts[k] in text


def test_correction_comes_after_old_date():
    for c in dev_calls(200):
        if "old_date" in c.facts:
            text = " ".join(t for _, t in c.turns)
            assert text.rfind(c.facts["date"]) > text.find(c.facts["old_date"])


def test_cold_carries_nothing():
    for c in dev_calls(20):
        assert score(c, make_brief(c, "cold"))["n_carried"] == 0


def test_card_uses_corrected_date():
    cs = [c for c in dev_calls(200) if "old_date" in c.facts]
    assert cs
    for c in cs:
        card, _ = extract_card(c)
        assert card["date"] == c.facts["date"]
        assert not score(c, make_brief(c, "slot_card"))["ambiguous"]


def test_full_transcript_carries_both_dates_when_corrected():
    cs = [c for c in dev_calls(200) if "old_date" in c.facts]
    assert all(score(c, make_brief(c, "full"))["ambiguous"] for c in cs)


def test_stale_detected_when_old_date_last():
    c = [c for c in dev_calls(200) if "old_date" in c.facts][0]
    s = score(c, f"Date: {c.facts['date']}. No wait {c.facts['old_date']}.")
    assert s["stale"] and not s["carried"]["date"]


def test_whisper_slower_than_screen():
    c = dev_calls(1)[0]
    b = make_brief(c, "full")
    assert score(c, b, "whisper")["seconds"] > score(c, b, "screen")["seconds"]


def test_card_plus_never_worse_than_card():
    for c in dev_calls(100) + heldout_calls(100):
        assert score(c, make_brief(c, "card_plus"))["n_carried"] >= score(c, make_brief(c, "slot_card"))["n_carried"]


def test_heldout_card_is_brittle_and_card_plus_recovers():
    ho = evaluate(heldout_calls(200))
    assert summary(ho["slot_card"])["all_facts"][0] < 0.2
    assert summary(ho["card_plus"])["all_facts"][0] > 0.9


def test_bootstrap_bounds():
    m, lo, hi = bootstrap_ci([0, 1] * 50)
    assert lo <= m <= hi and abs(m - 0.5) < 1e-9
