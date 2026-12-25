import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from handoff.machine import HARDENED, HARDENED_RETRY, NAIVE, start  # noqa: E402
from handoff.sim import Rates, any_violation_rate, simulate, weights  # noqa: E402


def test_weights_sum_to_one_while_ringing():
    w = weights(start(NAIVE), Rates())
    assert abs(sum(w.values()) - 1.0) < 1e-9 and w["tick"] > 0


def test_sim_is_seeded():
    assert simulate(NAIVE, 500, seed=3) == simulate(NAIVE, 500, seed=3)


def test_hardened_sim_has_no_violations():
    assert any_violation_rate(HARDENED, 3000) == 0.0
    assert any_violation_rate(HARDENED_RETRY, 3000) == 0.0


def test_retry_bridges_more_than_plain_hardened():
    a = simulate(HARDENED, 5000)["outcomes"].get("bridged", 0)
    b = simulate(HARDENED_RETRY, 5000)["outcomes"].get("bridged", 0)
    assert b > a + 0.03


def test_every_sim_call_finishes():
    assert "unfinished" not in simulate(NAIVE, 3000)["outcomes"]
