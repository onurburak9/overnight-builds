"""Score the CLI's own clips.json against generator truth (v10: exact CLI default on fresh renders).
usage: python tools/cli_score.py /tmp/b10 A B C D"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clipfactory import evaluate as E  # noqa: E402

root = Path(sys.argv[1])
tot = n = sc = lc = dec = 0
rows = {}
for sid in sys.argv[2:]:
    truth = json.loads((root / sid / "truth.json").read_text())
    clips = json.loads((root / sid / "out" / "clips" / "clips.json").read_text())
    h = E.hits(clips, truth["highlights"])
    h5 = E.hits(clips, truth["highlights"], 0.5)
    s = E.boundary_violations(clips, truth["sentences"])
    l = E.boundary_violations(clips, truth["lines"])
    d = sum(E.hits(clips, truth["decoys"]))
    log = (root / sid / "run.log").read_text()
    rows[sid] = {"hits": f"{sum(h)}/{len(h)}", "iou50": sum(h5), "sentence_cuts": s, "line_cuts": l, "decoys": d,
                 "log_tail": log.strip().splitlines()[-3:]}
    tot += sum(h); n += len(h); sc += s; lc += l; dec += d
    print(sid, rows[sid])
print(f"total {tot}/{n}, sentence cuts {sc}, line cuts {lc}, decoys {dec}")
json.dump({"per": rows, "total": f"{tot}/{n}", "sentence_cuts": sc, "line_cuts": lc, "decoys": dec}, sys.stdout if False else open(root / "cli_score.json", "w"), indent=1)
