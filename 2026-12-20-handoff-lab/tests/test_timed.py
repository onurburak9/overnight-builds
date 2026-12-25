import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handoff import machine  # noqa: E402
from handoff.check import check  # noqa: E402
from handoff.machine import HARDENED_RETRY, enabled_events, start, step  # noqa: E402
from handoff.sim import Rates, simulate  # noqa: E402


@pytest.fixture
def timed():
    with machine.model(timed=True):
        yield


def _to_decision(p):
    s = step(start(p), "answer_human", p)
    assert s.phase == "awaiting_decision"
    return s


def test_untimed_has_no_decision_tick():
    s = _to_decision(HARDENED_RETRY)
    assert "decision_tick" not in enabled_events(s)


def test_timeout_hangs_up_and_retries_once(timed):
    p = HARDENED_RETRY
    s = _to_decision(p)
    for _ in range(machine.DECISION_TIMEOUT_S // machine.DECISION_TICK_S):
        s = step(s, "decision_tick", p)
    assert s.phase == "ringing" and s.dials[0] == 2   # not a refusal: one retry allowed
    assert not s.refused[0]


def test_no_timeout_waits_until_cap(timed):
    p = replace(HARDENED_RETRY, decision_timeout=False)
    s = _to_decision(p)
    n = 0
    while "decision_tick" in enabled_events(s):
        s = step(s, "decision_tick", p)
        n += 1
    assert n * machine.DECISION_TICK_S == machine.DECISION_CAP_S
    assert s.phase == "awaiting_decision"


def test_timed_hardened_is_clean(timed):
    r = check(HARDENED_RETRY, depth=70)
    assert r.clean and r.states > 5000


def test_bridge_takes_time_but_hold_audio_covers_it(timed):
    p = HARDENED_RETRY
    s = step(_to_decision(p), "human_accept", p)
    s = step(s, "bridge_complete", p)
    assert s.outcome == "bridged" and s.max_silence_s == 0


def test_untimed_sim_unchanged_by_new_fields():
    r = simulate(HARDENED_RETRY, 2000, Rates(silent_leg=0.5), seed=1)   # silent_leg ignored untimed
    r0 = simulate(HARDENED_RETRY, 2000, Rates(), seed=1)
    assert r["outcomes"] == r0["outcomes"]


def test_timed_scenarios_hardened_pass_defaults_fail():
    from handoff.adapter import TIMED_SCENARIOS, ModelAgent, run_suite
    from handoff.machine import WTT_DEFAULTS
    names = {s.name for s in TIMED_SCENARIOS}
    res = {r["scenario"]: r for r in run_suite(ModelAgent(HARDENED_RETRY), timed=True)
           if r["scenario"] in names}
    assert len(res) == 4 and all(r["ok"] for r in res.values()), res
    d = {r["scenario"]: r for r in run_suite(ModelAgent(WTT_DEFAULTS), timed=True)}
    assert not d["human answers and goes silent"]["ok"]
    assert machine.TIMED is False
    assert len(TIMED_SCENARIOS) == 4


def test_i7_no_timeout_breaks_wait_limit(timed):
    """Review 3 H2: with I7 the accept window is a rule guard, not only an outcome knob."""
    no_to = replace(HARDENED_RETRY, decision_timeout=False)
    r = check(no_to, depth=70)
    assert "I7" in r.violating_paths
    assert "I7" not in check(HARDENED_RETRY, depth=70).violating_paths


def test_i7_window_at_limit_is_clean(timed):
    old = machine.DECISION_TIMEOUT_S
    try:
        machine.DECISION_TIMEOUT_S = machine.MAX_DECISION_WAIT_S - 5
        assert check(HARDENED_RETRY, depth=70).clean
    finally:
        machine.DECISION_TIMEOUT_S = old


def test_i7_untimed_never_fires():
    from handoff.check import violations
    from handoff.machine import NAIVE
    r = check(NAIVE, depth=40)
    assert "I7" not in r.violating_paths
    assert "I7" not in violations(start(NAIVE))


def test_untimed_still_one_ping_per_call():
    p = HARDENED_RETRY
    s = step(_to_decision(p), "caller_speaks", p)
    assert "caller_speaks" not in enabled_events(s)


def _ticks_to_timeout(s, p):
    for _ in range(machine.DECISION_TIMEOUT_S // machine.DECISION_TICK_S):
        s = step(s, "decision_tick", p)
    return s


def test_ivr_yes_waits_for_the_window_then_counts_as_refusal(timed):
    # Review 3 L3: a spoken "yes" with no keypress goes through the same window expiry as a
    # silent human, and that expiry marks it a refusal (never redialed).
    p = HARDENED_RETRY
    s = step(step(start(p), "answer_ivr", p), "human_accept", p)
    assert s.leg == "ivr_yes" and s.phase == "awaiting_decision"
    assert "human_accept" not in enabled_events(s)
    assert "decision_tick" in enabled_events(s)
    s = _ticks_to_timeout(s, p)
    assert s.refused[0] and s.dials[0] == 1          # no redial of the menu
    assert not s.leak


def test_silent_ivr_window_expiry_is_not_a_refusal(timed):
    # A menu that never says "yes" looks like a silent human to the agent: same rule, retry allowed.
    p = HARDENED_RETRY
    s = _ticks_to_timeout(step(start(p), "answer_ivr", p), p)
    assert not s.refused[0] and s.dials[0] == 2


def test_untimed_ivr_yes_is_still_an_instant_refusal():
    p = HARDENED_RETRY
    s = step(step(start(p), "answer_ivr", p), "human_accept", p)
    assert s.refused[0] and s.leg != "ivr_yes"


def test_timed_hardened_retry_still_clean_with_ivr_yes(timed):
    assert check(HARDENED_RETRY, depth=70).clean


def test_model_restores_globals_after_an_error():
    old = (machine.TIMED, machine.DECISION_TIMEOUT_S)
    with pytest.raises(RuntimeError):
        with machine.model(timed=True, timeout_s=40):
            assert machine.TIMED and machine.DECISION_TIMEOUT_S == 40
            raise RuntimeError
    assert (machine.TIMED, machine.DECISION_TIMEOUT_S) == old


def test_menu_yes_scenario_catches_a_spoken_yes_agent():
    from handoff.adapter import TIMED_SCENARIOS, ModelAgent, run_suite
    sc = {r["scenario"]: r for r in run_suite(ModelAgent(replace(HARDENED_RETRY, accept_by_keypress=False)),
                                               timed=True)}
    r = sc["menu says yes, never presses 1"]
    assert not r["ok"] and "I4" in r["violations"]


def test_caller_can_ping_again_after_ten_seconds_on_one_leg():
    # Review 3 L2: with time on, one more "hello?" per 10 s of waiting on the current leg.
    p = replace(HARDENED_RETRY, decision_timeout=False)
    with machine.model(timed=True):
        s = step(step(start(p), "answer_human", p), "caller_speaks", p)
        assert "caller_speaks" not in enabled_events(s)
        s = step(step(s, "decision_tick", p), "decision_tick", p)
        assert "caller_speaks" in enabled_events(s)
    s = step(step(start(p), "answer_human", p), "caller_speaks", p)
    assert "caller_speaks" not in enabled_events(s)      # untimed: once per call


def test_timed_check_restores_model_on_error(monkeypatch):
    """Review 3 L1 follow-up: scripts/timed_check.main runs inside machine.model(), so an error
    can't leave the time model on."""
    import importlib
    tc = importlib.import_module("scripts.timed_check")
    before = (machine.TIMED, machine.DECISION_TIMEOUT_S)

    def boom(n):
        assert machine.TIMED is True and machine.DECISION_TIMEOUT_S == 20
        raise RuntimeError("stop")
    monkeypatch.setattr(tc, "_main", boom)
    try:
        tc.main(1)
    except RuntimeError:
        pass
    assert (machine.TIMED, machine.DECISION_TIMEOUT_S) == before
