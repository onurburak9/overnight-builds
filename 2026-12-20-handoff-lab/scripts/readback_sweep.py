"""Review 4 M1: how much of the read-back gain is set by its own assumptions?

python3 -m scripts.readback_sweep -> readback_sweep.json
On HELDOUT3 (400 calls, full transcript brief), paired with and without read-back, over the
assumed miss rate (caller agrees to a wrong read-back) and the word-drop rate.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from handoff import calls  # noqa: E402
from handoff.brief import evaluate, paired_delta  # noqa: E402
from handoff.calls import heldout3_calls_v2  # noqa: E402


def main(n: int = 400):
    old = calls.MISS_READ_BACK
    rows = []
    try:
        for noise in (0.05, 0.15, 0.30):
            for miss in (0.0, 0.15, 0.30, 0.50):
                calls.MISS_READ_BACK = miss
                a = evaluate(heldout3_calls_v2(n, noise=noise), fuzzy=0.75)["full"]
                b = evaluate(heldout3_calls_v2(n, noise=noise, confirm=True), fuzzy=0.75)["full"]
                corr = [x for x in a if x["has_correction"]]
                stale_a = sum(x["stale"] for x in corr) / max(1, len(corr))
                rows.append({"noise": noise, "miss_read_back": miss, "stale_without": stale_a,
                             "stale_delta": paired_delta(a, b, "stale", True),
                             "all_facts_delta": paired_delta(a, b)})
    finally:
        calls.MISS_READ_BACK = old
    (ROOT / "readback_sweep.json").write_text(json.dumps({"n": n, "rows": rows}, indent=1))
    for r in rows:
        print(r["noise"], r["miss_read_back"], round(r["stale_without"] * 100, 1),
              [round(x * 100, 1) for x in r["stale_delta"]], [round(x * 100, 1) for x in r["all_facts_delta"]])


if __name__ == "__main__":
    main()
