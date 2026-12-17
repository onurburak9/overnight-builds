"""Score a parser on the blind text set (exact-event match)."""
from __future__ import annotations
import json, sys, importlib, collections
from pathlib import Path
from .names import Roster

ROOT = Path(__file__).resolve().parents[1]


def label_key(l):
    k = l["kind"]
    p = l.get("player")
    if k in ("undo", "fix_points"):
        p = None
    return (k, p, l.get("points") if k in ("shot", "fix_points") else None,
            l.get("made") if k == "shot" else None, l.get("assist") if k == "shot" else None,
            l.get("other") if k == "sub" else None)


def ev_key(e):
    k = e.key()
    return (k[0], None if k[0] in ("undo", "fix_points") else k[1], k[2] if k[0] in ("shot", "fix_points") else None,
            k[3] if k[0] == "shot" else None, k[4] if k[0] == "shot" else None, k[5] if k[0] == "sub" else None)


def load_roster():
    return Roster.from_dict(json.loads((ROOT / "data/roster.json").read_text()))


def score(module="courtside.parser", path=ROOT / "data/blind/calls.jsonl", verbose=False):
    P = importlib.import_module(module).Parser(load_roster())
    rows = [json.loads(l) for l in open(path)]
    ok = 0
    by = collections.Counter(); byok = collections.Counter(); fails = []
    for r in rows:
        e = P.parse(r["text"])
        good = ev_key(e) == label_key(r["label"])
        k = r["label"]["kind"]
        by[k] += 1; byok[k] += good; ok += good
        if not good:
            fails.append((r["id"], r["text"], label_key(r["label"]), ev_key(e)))
    if verbose:
        for f in fails:
            print(*f, sep="  |  ")
    return {"n": len(rows), "acc": ok / len(rows), "by_kind": {k: f"{byok[k]}/{by[k]}" for k in by}, "fails": fails}


if __name__ == "__main__":
    m = sys.argv[1] if len(sys.argv) > 1 else "courtside.parser"
    r = score(m, verbose="-v" in sys.argv)
    print(m, f"{r['acc']:.3f}", r["n"], r["by_kind"])
