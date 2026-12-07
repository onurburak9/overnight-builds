"""Summarize turn_latency JSONL files offline, grouped by model combo.

    python analyze_jsonl.py latency-*.jsonl [--budget 1.0] [--by llm|stt|tts|combo]

Prints p50/p90/p95 e2e per group, % over budget, the stage most often to blame, and how
much preemptive generation overlapped (critical_path - e2e) on the median turn.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from typing import Iterable

from turn_latency import percentile


def load(paths: Iterable[str]) -> list[dict]:
    rows = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    o = json.loads(line)
                except json.JSONDecodeError:
                    print(f"{p}:{n}: skipped, not JSON", file=sys.stderr)
                    continue
                if isinstance(o, dict) and "stages" in o:
                    rows.append(o)
    return rows


def group_key(row: dict, by: str) -> str:
    m = row.get("models") or {}
    if by == "combo":
        return " + ".join(m.get(k, "?") for k in ("stt", "llm", "tts"))
    return m.get(by, "?")


def summarize(rows: list[dict], *, budget: float = 1.0, by: str = "llm") -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[group_key(r, by)].append(r)
    out = []
    for key, rs in groups.items():
        e2e = [r["e2e"] for r in rs if isinstance(r.get("e2e"), (int, float))]
        over = [r for r in rs if isinstance(r.get("e2e"), (int, float)) and r["e2e"] > budget]
        blame = Counter(r.get("worst_stage") for r in over if r.get("worst_stage"))
        ov = [r["overlap"] for r in rs if isinstance(r.get("overlap"), (int, float))]
        # A turn counts as "preemptive helped" when overlap is meaningfully positive (>20 ms):
        # the stage sum exceeded the measured e2e, so some work ran before the turn was confirmed.
        saved = [x for x in ov if x > 0.02]
        out.append({
            "group": key, "turns": len(rs),
            "p50": percentile(e2e, 50), "p90": percentile(e2e, 90), "p95": percentile(e2e, 95),
            "over_pct": round(100 * len(over) / len(e2e), 1) if e2e else None,
            "blame": blame.most_common(1)[0][0] if blame else None,
            "overlap_p50": percentile(ov, 50),
            "preemptive_hit_pct": round(100 * len(saved) / len(ov), 1) if ov else None,
            "preemptive_saved_p50": percentile(saved, 50),
            "interrupted_pct": round(100 * sum(bool(r.get("interrupted")) for r in rs) / len(rs), 1),
        })
    return sorted(out, key=lambda g: -(g["p90"] or 0))


def render(groups: list[dict], budget: float) -> str:
    ms = lambda x: "-" if x is None else f"{x * 1000:.0f}"
    w = max([len(g["group"]) for g in groups] + [5])
    lines = [f"{'group':<{w}}  {'turns':>5} {'p50':>6} {'p90':>6} {'p95':>6} {'>' + format(budget, 'g') + 's':>6} {'overlap':>7}  blame"]
    for g in groups:
        lines.append(f"{g['group']:<{w}}  {g['turns']:>5} {ms(g['p50']):>6} {ms(g['p90']):>6} {ms(g['p95']):>6} "
                     f"{(str(g['over_pct']) + '%') if g['over_pct'] is not None else '-':>6} {ms(g['overlap_p50']):>7}  {g['blame'] or '-'}")
    for g in groups:
        if g.get("preemptive_hit_pct"):
            lines.append(f"  {g['group']}: preemptive saved a median {ms(g['preemptive_saved_p50'])} ms "
                         f"on {g['preemptive_hit_pct']}% of turns")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--budget", type=float, default=1.0, help="e2e budget in seconds")
    ap.add_argument("--by", choices=["llm", "stt", "tts", "combo"], default="llm")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    a = ap.parse_args(argv)
    groups = summarize(load(a.files), budget=a.budget, by=a.by)
    print(json.dumps(groups, indent=2) if a.json else render(groups, a.budget))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
