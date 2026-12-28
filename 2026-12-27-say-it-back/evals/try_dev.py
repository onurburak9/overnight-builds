import sys, numpy as np
from evals.simulate import *
W = World(sys.argv[1]); kinds = tuple(sys.argv[2].split(",")); reps = int(sys.argv[3]) if len(sys.argv) > 3 else 5
print(len([i for i in W.items if i["u"]["kind"] in kinds]), "recordings")
P = [("accept", {}), ("readback", {}), ("chunks", {}), ("doubt", {}), ("doubt+readback", {}), ("doubt", dict(shuffle=True)), ("doubt+readback", dict(shuffle=True))] + ([("doubt", dict(use_list=True)), ("doubt+readback", dict(use_list=True))] if "letters" in kinds else [])
for n in (0.8,):
    for p, kw in P:
        R = table(W, kinds, (p,), Caller(notice=n), reps, **kw)[p]
        print(f"notice {n:.2f} {p + (' shuffled' if 'shuffle' in kw else ' +list' if kw else ''):22} wrong {100*np.mean([r[1] for r in R]):5.1f}  unresolved {100*np.mean([r[2] for r in R]):4.1f}  right {100*np.mean([not r[1] and not r[2] for r in R]):4.1f}  +{np.mean([r[3] for r in R]):.1f} s")
