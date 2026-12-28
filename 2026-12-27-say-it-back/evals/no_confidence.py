"""How many wrong characters sit in the most doubtful tenth, with and without token confidence and timing (ties broken at random, 200 times)."""
import json, numpy as np
from evals.fit_doubt import data, auc
from sayback.doubt import weights, NAMES
D = [d for d in data("held", "phone")["parakeet"] if len(d["hs"])]; w = np.array(weights()["parakeet"]["wrong"]); out = {}
y = np.concatenate([d["wrong"] for d in D]); X = np.vstack([d["X"] for d in D]); rng = np.random.default_rng(0); n = round(.1 * len(y))
for name, off in (("all", []), ("no confidence", ["neglogp"]), ("no confidence or timing", ["neglogp", "gap"])):
    v = w.copy(); v[[NAMES.index(o) for o in off]] = 0; S = X @ v; c = [y[np.lexsort((rng.random(len(S)), -S))[:n]].sum() for _ in range(200)]
    out[name] = [round(float(auc(S, y)), 2), round(float(np.mean(c)), 1), int(y.sum())]; print(name, "auc, wrong ones in the top tenth, all wrong ones:", out[name])
json.dump(out, open("results/no_confidence.json", "w"))
