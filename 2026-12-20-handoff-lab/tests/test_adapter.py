import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handoff.adapter import SCENARIOS, ModelAgent, run_scenario, run_suite  # noqa: E402
from handoff.machine import HARDENED, NAIVE  # noqa: E402


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s.name for s in SCENARIOS])
def test_hardened_passes_each_scenario(sc):
    r = run_scenario(ModelAgent(HARDENED), sc)
    assert r["ok"], r


def test_naive_fails_every_scenario():
    assert not any(r["ok"] for r in run_suite(ModelAgent(NAIVE)))


def test_scenario_names_unique():
    assert len({s.name for s in SCENARIOS}) == len(SCENARIOS)


def test_observation_rules_match_model_rules_everywhere():
    """Judging on harness-visible observations gives the same verdicts as the model's own state,
    on every terminal state the checker can reach for three policies."""
    from handoff.adapter import observation_from_state, violations_from_observation
    from handoff.check import violations
    from handoff.machine import WTT_DEFAULTS, enabled_events, start, step
    for p in (NAIVE, WTT_DEFAULTS, HARDENED):
        seen, stack = set(), [start(p)]
        while stack:
            s = stack.pop()
            if s in seen:
                continue
            seen.add(s)
            assert sorted(violations(s)) == sorted(violations_from_observation(observation_from_state(s))), s
            stack.extend(step(s, e, p) for e in enabled_events(s))


def test_observation_rules_match_model_rules_with_time():
    """Same check with the time model on, so I7 (wait on one leg) and the IVR window path are
    judged from harness-visible fields too."""
    from handoff import machine
    from handoff.adapter import observation_from_state, violations_from_observation
    from handoff.check import violations
    from handoff.machine import HARDENED_RETRY, WTT_DEFAULTS, enabled_events, start, step
    with machine.model(timed=True):
        for p in (WTT_DEFAULTS, HARDENED_RETRY):
            seen, stack = set(), [start(p)]
            while stack:
                s = stack.pop()
                if s in seen:
                    continue
                seen.add(s)
                assert sorted(violations(s)) == sorted(violations_from_observation(observation_from_state(s))), s
                stack.extend(step(s, e, p) for e in enabled_events(s))
            assert len(seen) > 1000
