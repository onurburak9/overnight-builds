"""Pick each letter's word on voices 0-5, then count on voices 6-9, which played no part in the choice."""
import json, glob, collections
import numpy as np
from evals.alphabet import CAND
from sayback.spoken import _tokens
NATO = dict(zip(CAND, "alpha bravo Charlie delta echo foxtrot golf hotel India Juliet kilo Lima Mike November Oscar papa Quebec Romeo sierra tango uniform Victor whiskey x-ray yankee Zulu".split()))
R = [p for f in glob.glob("results/alphabet_parakeet_*.json") for p in json.load(open(f))]
hit = lambda p: p["word"].lower().replace("-", "") in "".join(_tokens(p["text"])[0])
tune = collections.defaultdict(list); test = collections.defaultdict(dict)
for p in R:
    if p["voice"] < 6: tune[p["letter"], p["word"]].append(hit(p))
    else: test[p["letter"], p["word"]][p["voice"]] = hit(p)
best = {c: max(CAND[c], key=lambda w: (np.mean(tune[c, w]), -CAND[c].index(w))) for c in CAND}
V = sorted({v for d in test.values() for v in d})
def score(words):
    m = np.array([[test[c, w][v] for v in V if v in test[c, w]] for c, w in words.items()], float); return m
print("voices", V, best)
for n, w in (("first names (ours)", {c: CAND[c][0] for c in CAND}), ("NATO", NATO), ("chosen", best)):
    m = score(w); print(f"{n:20} {int(m.sum())}/{m.size} = {m.mean():.0%}", "missed:", [f"{w[c]} {int(r.sum())}/{len(r)}" for c, r in zip(CAND, m) if r.mean() < .75])
json.dump(best, open("results/alphabet_choice.json", "w"))
