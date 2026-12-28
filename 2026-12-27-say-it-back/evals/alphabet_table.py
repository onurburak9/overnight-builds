"""Which example word survives? Per letter: how often the word itself is written correctly, over synthetic voices."""
import json, glob, collections, sys
from evals.alphabet import CAND
from sayback.spoken import _tokens
T = collections.defaultdict(list)
for f in glob.glob("results/alphabet_*_*.json"):
    s = f.split("_")[-2]
    if len(sys.argv) > 1 and s != sys.argv[1]: continue
    for p in json.load(open(f)): T[p["letter"], p["word"]].append(p["word"].lower().replace("-", "") in "".join(_tokens(p["text"])[0]))
best = {c: max(CAND[c], key=lambda w: (sum(T[c, w]) / max(1, len(T[c, w])), -CAND[c].index(w))) for c in CAND}
for c in CAND: print(c, "  ".join(f"{w}{'*' if w == best[c] else ''} {sum(T[c, w])}/{len(T[c, w])}" for w in CAND[c]))
tot = lambda ws: f"{sum(sum(T[c, w]) for c, w in ws)}/{sum(len(T[c, w]) for c, w in ws)}"
print("ours", tot([(c, CAND[c][0]) for c in CAND]), " NATO-style", tot([(c, w) for c in CAND for w in CAND[c] if w.lower() in "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec romeo sierra tango uniform victor whiskey x-ray yankee zulu".split()]), " best (chosen on these voices)", tot(best.items()))
