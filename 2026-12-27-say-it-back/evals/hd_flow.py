"""The same checks on an HD line (held-out first hearings). The caller's short answers still come from the phone-line pools, and a repeat is
the same hearing again, so this is on the cautious side for HD."""
import json, sys, numpy as np
from evals.simulate import World, Caller, table
from evals.first_hearing import boot
out = {}; system = sys.argv[1] if len(sys.argv) > 1 else "parakeet"
for cond in ("phone", "hd"):
    W = World(system, cond, "held")
    for kind in ("letters", "mixed"):
        for p, R in table(W, (kind,), ("accept", "readback", "chunks"), Caller(), 10).items():
            lo, hi = boot([(s, w) for s, w, _, _ in R]); v = [100*np.mean([r[1] for r in R]), 100*lo, 100*hi, 100*np.mean([r[2] for r in R]), np.mean([r[3] for r in R])]
            out[f"{cond}|{kind}|{p}"] = [round(float(x), 1) for x in v]; print(cond, kind, p, out[f"{cond}|{kind}|{p}"])
json.dump(out, open("results/hd_flow.json" if system == "parakeet" else f"results/hd_flow_{system}.json", "w"))
