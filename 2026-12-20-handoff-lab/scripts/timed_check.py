"""Review 2 M5: does giving the decision and the bridge a duration change any guard's value?

python3 -m scripts.timed_check  -> timed.json
Turns machine.TIMED on, then: exhaustive check of the hardened + retry agent with and without the
new decision_timeout guard; one-guard-off ablation (which invariants break); and a weighted sim of
defaults vs hardened (with / without the timeout) across shares of silent legs.
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from handoff import machine  # noqa: E402
from handoff.check import check, shortest_traces  # noqa: E402
from handoff.machine import FLAG_NAMES, HARDENED_RETRY, WTT_DEFAULTS  # noqa: E402
from handoff.sim import Rates, simulate  # noqa: E402

DEPTH = 70


def rep(p):
    r = check(p, depth=DEPTH)
    return {"policy": p.name, "states": r.states, "paths": r.paths, "truncated": r.truncated,
            "violating_paths": r.violating_paths, "clean": r.clean}


def main(n: int = 10_000):
    # machine.model() restores TIMED and DECISION_TIMEOUT_S however this ends (review 3 L1).
    with machine.model(timed=True, timeout_s=20):
        return _main(n)


def timeout_sweep(no_to, n, seeds=(21, 22, 23, 24)):
    """Bridged share by accept window and silent-leg share; mean over seeds, plus the paired
    difference (window minus no timeout) with its min and max over seeds."""
    rows = []
    for silent in (0.0, 0.1, 0.2, 0.3):
        r = replace(Rates(), silent_leg=silent)
        base = [simulate(no_to, n, r, seed=sd)["outcomes"].get("bridged", 0) for sd in seeds]
        row = {"silent_leg": silent, "no_timeout": sum(base) / len(base)}
        for t in (10, 15, 20, 30, 40):
            with machine.model(timed=True, timeout_s=t):
                v = [simulate(HARDENED_RETRY, n, r, seed=sd)["outcomes"].get("bridged", 0) for sd in seeds]
            d = [a - b for a, b in zip(v, base)]
            row[str(t)] = sum(v) / len(v)
            row["diff_" + str(t)] = [sum(d) / len(d), min(d), max(d)]
        rows.append(row)
    return rows


def _bridged(p, n, r, seeds):
    v = [simulate(p, n, r, seed=sd) for sd in seeds]
    return (sum(x["outcomes"].get("bridged", 0) for x in v) / len(v),
            sum(x["violations"].get("I7", 0) for x in v) / len(v))


def timed_grid(no_to, n, seeds=(41, 42)):
    """Review 3 M4: vary the timed assumptions themselves. silent_leg x t_accept, bridged share for
    no window / 20 s / 40 s, and how often the no-window agent breaks I7."""
    rows = []
    for silent in (0.0, 0.1, 0.3):
        for ta in (0.15, 0.3, 0.5):
            r = replace(Rates(), silent_leg=silent, t_accept=ta)
            none_b, none_i7 = _bridged(no_to, n, r, seeds)
            row = {"silent_leg": silent, "t_accept": ta, "no_timeout": none_b, "no_timeout_I7": none_i7}
            for t in (20, 40):
                with machine.model(timed=True, timeout_s=t):
                    row[str(t)], row["I7_" + str(t)] = _bridged(HARDENED_RETRY, n, r, seeds)
                row["diff_" + str(t)] = row[str(t)] - none_b
            rows.append(row)
    return rows


def repeat_sensitivity(no_to, n, seeds=(51, 52)):
    """Review 3 M3: is a target that went silent silent again on the redial? silent_repeat None is
    the old fresh draw; 1.0 means the same person stays away."""
    rows = []
    for silent in (0.1, 0.3):
        for rep_ in (None, 0.5, 0.8, 1.0):
            r = replace(Rates(), silent_leg=silent, silent_repeat=rep_)
            none_b, _ = _bridged(no_to, n, r, seeds)
            row = {"silent_leg": silent, "silent_repeat": rep_, "no_timeout": none_b}
            for t in (20, 40):
                with machine.model(timed=True, timeout_s=t):
                    row[str(t)], _ = _bridged(HARDENED_RETRY, n, r, seeds)
                row["diff_" + str(t)] = row[str(t)] - none_b
            rows.append(row)
    return rows


def sim_ablation(n, rates):
    out = {}
    for timed in (False, True):
        with machine.model(timed=timed):
            base = simulate(HARDENED_RETRY, n, rates, seed=31)
            row = {"all guards": {"bridged": base["outcomes"].get("bridged", 0), "worst_rule": 0}}
            for f in FLAG_NAMES:
                s = simulate(replace(HARDENED_RETRY, **{f: False}), n, rates, seed=31)
                row[f] = {"bridged": s["outcomes"].get("bridged", 0),
                          "worst_rule": max(s["violations"].values(), default=0)}
        out["timed" if timed else "untimed"] = row
    return out


def _main(n):
    t0 = time.time()
    out = {"depth": DEPTH, "decision_tick_s": machine.DECISION_TICK_S,
           "decision_timeout_s": machine.DECISION_TIMEOUT_S, "decision_cap_s": machine.DECISION_CAP_S,
           "bridge_s": machine.BRIDGE_S}
    no_to = replace(HARDENED_RETRY, name="hardened + retry, no decision timeout", decision_timeout=False)
    out["hardened_retry"] = rep(HARDENED_RETRY)
    out["hardened_retry_no_timeout"] = rep(no_to)
    out["wtt"] = rep(WTT_DEFAULTS)
    abl = {}
    for f in FLAG_NAMES:
        r = check(replace(HARDENED_RETRY, **{f: False}), depth=DEPTH)
        abl[f] = sorted(r.violating_paths) + (["truncated"] if r.truncated else [])
    out["ablation_timed"] = abl
    abl0 = {}
    with machine.model(timed=False):
        for f in FLAG_NAMES:
            r = check(replace(HARDENED_RETRY, **{f: False}), depth=40)
            abl0[f] = sorted(r.violating_paths) + (["truncated"] if r.truncated else [])
    out["ablation_untimed"] = abl0
    out["ablation_changed"] = {f: {"untimed": abl0[f], "timed": abl[f]} for f in FLAG_NAMES
                               if abl0[f] != abl[f]}
    out["traces_no_timeout"] = {k: list(v) for k, v in shortest_traces(no_to, depth=40).items()}
    sims = []
    for silent in (0.0, 0.1, 0.2, 0.3):
        r = replace(Rates(), silent_leg=silent)
        row = {"silent_leg": silent}
        for key, p in (("defaults", WTT_DEFAULTS), ("hardened", HARDENED_RETRY), ("hardened_no_timeout", no_to)):
            s = simulate(p, n, r, seed=21)
            row[key + "_bridged"] = s["outcomes"].get("bridged", 0)
            row[key + "_outcomes"] = s["outcomes"]
            row[key + "_violations"] = s["violations"]
        sims.append(row)
    out["sim"] = sims
    out["sim_n"] = n
    out["timeout_sweep"] = timeout_sweep(no_to, n)
    out["timeout_sweep_seeds"] = [21, 22, 23, 24]
    out["max_decision_wait_s"] = machine.MAX_DECISION_WAIT_S
    out["silent_repeat_default"] = Rates().silent_repeat
    out["timed_grid"] = timed_grid(no_to, n)
    out["repeat_sensitivity"] = repeat_sensitivity(no_to, n)
    out["sim_ablation"] = {"rates": "default, silent_leg 0.1 (timed only)", "n": n,
                           **sim_ablation(n, replace(Rates(), silent_leg=0.1))}
    out["seconds"] = round(time.time() - t0, 1)
    (ROOT / "timed.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    o = main()
    print(json.dumps({k: o[k] for k in ("hardened_retry", "hardened_retry_no_timeout", "wtt", "ablation_changed", "seconds")}, indent=1))
    for row in o["sim"]:
        print(row["silent_leg"], round(row["defaults_bridged"], 3), round(row["hardened_bridged"], 3),
              round(row["hardened_no_timeout_bridged"], 3))
