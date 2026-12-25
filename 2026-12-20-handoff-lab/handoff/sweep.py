"""Sensitivity: does the defaults-vs-hardened gap hold when the assumed rates move?

python -m handoff.sweep  -> sweep.json
"""
from __future__ import annotations

import itertools
import json
from dataclasses import replace
from pathlib import Path

from .machine import HARDENED_RETRY, WTT_DEFAULTS
from .sim import Rates, simulate

GRID = {
    "answer_human": [0.08, 0.15, 0.25],
    "answer_machine": [0.01, 0.03, 0.06],
    "hangup_in_silence": [0.04, 0.10, 0.20],
    "caller_speaks": [0.03, 0.10, 0.20],
}


def main(n: int = 3000, out: Path = Path(__file__).resolve().parents[1] / "sweep.json",
         timed: bool = False, silent_leg: float = 0.1):
    """timed=True: decision time on (machine.TIMED), silent_leg share of answered legs never decide."""
    from . import machine
    old, machine.TIMED = machine.TIMED, timed
    try:
        return _run(n, out, timed, silent_leg)
    finally:
        machine.TIMED = old


def _run(n, out, timed, silent_leg):
    rows = []
    keys = list(GRID)
    for combo in itertools.product(*(GRID[k] for k in keys)):
        r = replace(Rates(), silent_leg=silent_leg if timed else 0.0, **dict(zip(keys, combo)))
        a = simulate(WTT_DEFAULTS, n, r, seed=11)
        b = simulate(HARDENED_RETRY, n, r, seed=11)
        rows.append({**dict(zip(keys, combo)),
                     "defaults_bridged": a["outcomes"].get("bridged", 0),
                     "defaults_voicemail_brief": a["violations"].get("I4", 0),
                     "hardened_bridged": b["outcomes"].get("bridged", 0),
                     "hardened_breaks": sum(b["violations"].values())})
    gaps = [x["hardened_bridged"] - x["defaults_bridged"] for x in rows]
    summary = {"cells": len(rows), "gap_min": min(gaps), "gap_max": max(gaps),
               "gap_median": sorted(gaps)[len(gaps) // 2],
               "hardened_breaks_max": max(x["hardened_breaks"] for x in rows),
               "voicemail_brief_range": [min(x["defaults_voicemail_brief"] for x in rows),
                                         max(x["defaults_voicemail_brief"] for x in rows)]}
    out.write_text(json.dumps({"grid": GRID, "n_per_cell": n, "timed": timed,
                               "silent_leg": silent_leg if timed else None,
                               "summary": summary, "rows": rows}, indent=1))
    return summary


if __name__ == "__main__":
    import sys
    if "--timed" in sys.argv:
        print(main(out=Path(__file__).resolve().parents[1] / "sweep_timed.json", timed=True))
    else:
        print(main())
