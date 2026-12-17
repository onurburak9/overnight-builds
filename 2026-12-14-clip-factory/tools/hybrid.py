"""8(f) Dec 15 4 AM: structure score (length + sustained) plus word cues scaled down as a tie-breaker, leave one stream
out (word signs learned on the other 3). usage: python tools/hybrid.py <bench dir with A..D transcript_rs + truth>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clipfactory import evaluate as E, score as S, tune as T  # noqa: E402

KEYS = [k for k in S.DEFAULT_WEIGHTS if k not in ("loudness", "rate")]
streams = T.load(sys.argv[1], "ABCD", "transcript_rs.json")
for lam in (0.0, 0.1, 0.25, 0.5, 1.0):
    tot = dec = 0
    per = []
    for st in streams:
        w, _ = T.unit_weights([s for s in streams if s["id"] != st["id"]], KEYS)
        words = {k: v for k, v in w.items() if k not in ("length", "sustained")}
        S.score(st["wins"], words, "text")
        for x in st["wins"]:
            x["_h"] = x["f"]["length"] + x["f"]["sustained"] + lam * x["score"] / 0.1
        c = S.pick(st["wins"], len(st["labels"]), key="_h")
        h = sum(E.hits(c, st["labels"]))
        tot += h
        dec += sum(E.hits(c, [d for d in st["decoys"]]))
        per.append(f"{st['id']}:{h}")
    print(f"lambda {lam}: {tot}/30 decoys {dec} {' '.join(per)}")
