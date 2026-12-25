import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handoff.brief import evaluate, evaluate_cue, extract_cue_card, summary  # noqa: E402
from handoff.calls import (HELDOUT, HELDOUT2, heldout2_calls_v2, make_call_v2)  # noqa: E402


def test_confirm_keeps_rest_of_call_identical():
    for seed in range(200):
        a = make_call_v2(seed, HELDOUT, 0.15)
        b = make_call_v2(seed, HELDOUT, 0.15, confirm=True)
        # Drop each read-back line and the caller's reply after it (the reply may lose its first
        # word since review 4 L7, so match by position, not by its opening).
        strip, skip = [], False
        for t in b.turns:
            if skip:
                skip = False
                continue
            if t[0] == "agent" and t[1].startswith("Just to confirm"):
                skip = True
                continue
            strip.append(t)
        assert strip == a.turns


def test_confirm_only_on_corrected_calls():
    for seed in range(100):
        c = make_call_v2(seed, HELDOUT2, 0.15, confirm=True)
        has = any(t.startswith("Just to confirm") for _, t in c.turns)
        assert has == ("old_date" in c.facts)


def test_read_back_lists_old_date_first():
    for seed in range(300):
        c = make_call_v2(seed, HELDOUT2, 0.0, confirm=True)
        for w, t in c.turns:
            if t.startswith("Just to confirm: not"):
                assert t.index(c.facts["old_date"]) < t.index(c.facts["date"])


def test_confirm_cuts_stale_dates():
    plain = summary(evaluate(heldout2_calls_v2(400), fuzzy=0.75)["full"])["stale_rate_on_corrected"][0]
    conf = summary(evaluate(heldout2_calls_v2(400, confirm=True), fuzzy=0.75)["full"])["stale_rate_on_corrected"][0]
    assert plain > 0.02 and conf < plain / 2


def test_cue_card_beats_regex_card_on_unseen_phrasing():
    calls = heldout2_calls_v2(300)
    regex = summary(evaluate(calls, fuzzy=0.75)["slot_card"])["all_facts"][0]
    cue = summary(evaluate_cue(calls, fuzzy=0.75)["cue_card"])["all_facts"][0]
    assert regex == 0.0 and cue > 0.15


def test_cue_card_skips_escalation_and_reads_name():
    c = make_call_v2(5, HELDOUT2, 0.0)
    card, _ = extract_cue_card(c)
    assert card.get("name") == c.facts["name"]
    assert all("manager." not in v and "real person" not in v for v in card.values())


def test_frozen_cue_card_collapses_on_a_bank_written_after_the_freeze():
    # Review 2 H4: HELDOUT3 was written after CUES_V2 was frozen. The card alone carries all five
    # facts almost never; with the caller's unused lines it matches the full transcript.
    from handoff.calls import heldout3_calls_v2
    calls = heldout3_calls_v2(300)
    ev = evaluate_cue(calls, fuzzy=0.75)
    full = summary(evaluate(calls, fuzzy=0.75)["full"])["all_facts"][0]
    assert summary(ev["cue2_card"])["all_facts"][0] < 0.05
    assert abs(summary(ev["cue2_plus"])["all_facts"][0] - full) < 0.05


def test_frozen_cues_hold_no_heldout_only_words():
    from handoff.brief import CUES_V2, _ESC_V2
    from handoff.calls import DEV, DOMAINS
    dev_text = " ".join(x for v in DEV.values() for x in v).lower()
    facts = " ".join(x for d in DOMAINS.values() for v in d.values() for x in v).lower()
    generic = {"tried", "need", "would like", "looking for", "could you", "please", "problem", "issue",
               "because", "supervisor", "representative", "operator", "agent", "transfer", "someone",
               "i did", "can you"}
    for w in [c for v in CUES_V2.values() for c in v] + list(_ESC_V2):
        assert w in dev_text or w in generic, w
        assert w not in facts or w in dev_text, w


def test_read_back_can_fail_now():
    # Review 2 M1: a caller may agree to a wrong read-back, and short replies can lose a word.
    from handoff.calls import heldout3_calls_v2
    conf = summary(evaluate(heldout3_calls_v2(400, confirm=True), fuzzy=0.75)["full"])["stale_rate_on_corrected"][0]
    assert 0 < conf < 0.04


def test_paired_delta_is_signed_b_minus_a():
    from handoff.brief import paired_delta
    a = [{"all": False, "has_correction": True}, {"all": True, "has_correction": False}]
    b = [{"all": True, "has_correction": True}, {"all": True, "has_correction": False}]
    assert paired_delta(a, b)[0] == 0.5
    assert paired_delta(a, b, only_corrected=True)[0] == 1.0


def test_slot_accuracy_is_stricter_than_carried_anywhere():
    from handoff.brief import slot_accuracy
    from handoff.calls import dev_calls_v2, heldout3_calls_v2
    assert slot_accuracy(dev_calls_v2(100), "regex") == {k: 1.0 for k in ("name", "issue", "tried", "wants", "date")}
    h3 = heldout3_calls_v2(300)
    anywhere = summary(evaluate_cue(h3, fuzzy=0.75)["cue2_card"])["per_fact"]
    in_slot = slot_accuracy(h3, "cue2")
    assert all(in_slot[k] <= anywhere[k] + 1e-9 for k in in_slot)
    assert in_slot["wants"] < anywhere["wants"]


def test_frozen_cues_touch_heldout3_only_through_general_words():
    # Review 4 M3: check the frozen cue list against the bank it is scored on. Any cue that also
    # appears in HELDOUT3 must be in DEV or be a general English word from the allowlist.
    from handoff.brief import CUES_V2, _ESC_V2
    from handoff.calls import DEV, HELDOUT3
    dev_text = " ".join(x for v in DEV.values() for x in v).lower()
    h3 = " ".join(x for v in HELDOUT3.values() for x in v).lower()
    generic = {"tried", "need", "would like", "looking for", "could you", "please", "problem", "issue",
               "because", "supervisor", "representative", "operator", "agent", "transfer", "someone",
               "i did", "can you"}
    shared = [w for w in [c for v in CUES_V2.values() for c in v] + list(_ESC_V2) if w in h3]
    assert all(w in dev_text or w in generic for w in shared), shared


def test_readback_gain_tracks_word_drops_not_miss_rate():
    from handoff import calls
    from handoff.brief import evaluate, paired_delta
    from handoff.calls import heldout3_calls_v2
    old = calls.MISS_READ_BACK
    try:
        out = {}
        for noise in (0.05, 0.30):
            for miss in (0.15, 0.50):
                calls.MISS_READ_BACK = miss
                a = evaluate(heldout3_calls_v2(200, noise=noise), fuzzy=0.75)["full"]
                b = evaluate(heldout3_calls_v2(200, noise=noise, confirm=True), fuzzy=0.75)["full"]
                out[noise, miss] = paired_delta(a, b, "stale", True)[0]
    finally:
        calls.MISS_READ_BACK = old
    assert out[0.30, 0.15] < out[0.05, 0.15] <= 0          # more word drops, bigger drop in stale
    assert out[0.30, 0.50] <= 0 and calls.MISS_READ_BACK == old


def test_frozen_cue_lists_unchanged():
    # Review 4 M3: pin the frozen lists themselves, not the file they live in.
    import hashlib
    import json
    from handoff.brief import CUES_V2, FROZEN_CUES_SHA256, _ESC_V2
    blob = json.dumps([{k: list(v) for k, v in sorted(CUES_V2.items())}, sorted(_ESC_V2)]).encode()
    assert hashlib.sha256(blob).hexdigest() == FROZEN_CUES_SHA256
