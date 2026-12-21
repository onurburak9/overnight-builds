"""Dec 15 4:30 AM: per-highlight hit stability across the v5 and v10 renders of the same scripts.
Which highlights does each weight set find on both renders, on one, or on neither?
usage (from the repo root): python tools/stability.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from clipfactory import evaluate as E, score as S  # noqa: E402

RENDERS = ["results/v5", "results/v10"]
SETS = ["tuned", "ab", "structure"]


def flags(bench, sid, name):
    d = ROOT / bench / sid
    segs = json.loads((d / "transcript_rs.json").read_text())["segments"]
    labels = json.loads((d / "truth.json").read_text())["highlights"]
    _, ch = S.rank(segs, k=len(labels), weights=None if name == "tuned" else name)
    return E.hits(ch, labels), labels


def main():
    out = {}
    for name in SETS:
        both = one = none = 0
        rows = []
        for sid in "ABCD":
            f5, labels = flags(RENDERS[0], sid, name)
            f10, _ = flags(RENDERS[1], sid, name)
            for n, (a, b) in enumerate(zip(f5, f10)):
                both += a and b
                one += a != b
                none += not a and not b
                rows.append(f"{sid}{n + 1}:{'xx' if a and b else ('x.' if a else ('.x' if b else '..'))}")
        out[name] = {"both": both, "one": one, "neither": none, "per_label": rows}
        print(f"{name:10s} both {both:2d}  one {one:2d}  neither {none:2d}  " + " ".join(rows))
    # labels nobody finds on either render
    hard = [r.split(":")[0] for r in out["tuned"]["per_label"]
            if all(o["per_label"][i].endswith("..") for o in out.values()
                   for i in [out["tuned"]["per_label"].index(r)])]
    print("missed by every set on both renders:", " ".join(hard) or "none")
    out["missed_by_all"] = hard
    return out


if __name__ == "__main__":
    res = main()
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps(res, indent=1))
