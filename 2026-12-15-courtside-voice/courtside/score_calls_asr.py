"""Score parsers (v2 rule parser, snap) on the ASR'd isolated calls (the tuning set)."""
from __future__ import annotations
import json, collections, sys
from .score_text import load_roster, label_key, ev_key, ROOT
from .parser import Parser
from .snap import Snapper


def run(show=None):
    rows = [json.loads(l) for f in sorted((ROOT / "results/calls_asr").glob("*.jsonl")) for l in open(f)]
    roster = load_roster()
    ps = {"rules": Parser(roster), "snap": Snapper(roster)}
    acc = collections.defaultdict(lambda: [0, 0])
    for r in rows:
        for n, p in ps.items():
            e = p.parse(r["hyp"])
            ok = ev_key(e) == label_key(r["label"])
            a = acc[(n, r["system"], r["cond"])]; a[0] += ok; a[1] += 1
            if show and n == show and not ok and r["cond"] == "clean":
                print(r["system"], "|", r["ref"], "|", r["hyp"], "|", ev_key(e)[:4])
    for k, (o, n) in sorted(acc.items()):
        print(*k, f"{o/n:.3f}", n)


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
