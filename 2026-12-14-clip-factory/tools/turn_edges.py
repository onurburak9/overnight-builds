"""5e (Dec 15 3:45 AM): what would "clip edges only at speaker turns" cost? There's no diarization, so this uses the
generator's true line times as an oracle: keep only windows whose start and end are within 0.4 s of a line boundary.
usage: python tools/turn_edges.py <bench dir> <weights json>"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clipfactory import evaluate as E, score as S, tune as T  # noqa: E402

bench, wpath = sys.argv[1], sys.argv[2]
w = json.loads(Path(wpath).read_text())["weights"]
tot = tot_all = n_lab = 0
for st in T.load(bench, "ABCD", "transcript_rs.json"):
    truth = json.loads((Path(bench) / st["id"] / "truth.json").read_text())
    starts = [l["start"] for l in truth["lines"]]
    ends = [l["end"] for l in truth["lines"]]
    S.score(st["wins"], w, "text")
    ok = [x for x in st["wins"] if min(abs(x["start"] - t) for t in starts) <= 0.4 and min(abs(x["end"] - t) for t in ends) <= 0.4]
    k = len(st["labels"])
    a = E.hits(S.pick(st["wins"], k), st["labels"])
    b = E.hits(S.pick(ok, k), st["labels"])
    lines_bad = E.boundary_violations(S.pick(ok, k), truth["lines"])
    print(st["id"], f"windows {len(st['wins'])} -> {len(ok)}", f"hits {sum(a)} -> {sum(b)} of {k}", f"line cuts after {lines_bad}")
    tot_all += sum(a); tot += sum(b); n_lab += k
print(f"total hits {tot_all} -> {tot} of {n_lab}")
