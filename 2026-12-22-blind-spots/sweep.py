"""python sweep.py OUT.json bugs/a.json ...: every bug on every call, SEEDS each, rule checks only."""
import sys, json, os, collections
from concurrent.futures import ProcessPoolExecutor
from blindspots.calls import CALLS
from blindspots.checks import run_all
from mutcheck import key
SEEDS = range(int(os.environ.get("SEEDS", 3)))
_mods = {}
def one(a):
    from blindspots.run import run_call, load
    bug, n, seed = a
    if bug["id"] not in _mods: _mods.clear(); _mods[bug["id"]] = load(bug["edits"])
    try:
        r = run_call(CALLS[n], mods=_mods[bug["id"]], seed=seed)
        return bug["id"], n, seed, run_all(r, CALLS[n]), key(r)[:3], r["errors"]
    except Exception as e:
        return bug["id"], n, seed, None, None, [repr(e)[:300]]
if __name__ == "__main__":
    bugs = [dict(b, group=os.path.basename(f)[:-5]) for f in sys.argv[2:] for b in json.load(open(f))]
    jobs = [({"id": "clean", "edits": []}, n, s) for n in CALLS for s in SEEDS] + [(b, n, s) for b in bugs for n in CALLS for s in SEEDS]
    clean, out = {}, {b["id"]: dict(b, changed=collections.Counter(), found={}, errors=[]) for b in bugs}
    with ProcessPoolExecutor(4) as ex:
        for i, n, s, res, k, err in ex.map(one, jobs, chunksize=6):
            if i == "clean": clean[n, s] = k; continue
            o = out[i]
            if err: o["errors"].append([n, s, err[0]])
            if res is None: continue
            if k != clean[n, s]: o["changed"][n] += 1
            for layer, probs in res.items():
                if probs: o["found"].setdefault(layer, {}).setdefault(n, []).append(probs[0])
    json.dump(list(out.values()), open(sys.argv[1], "w"), indent=1)
    P = json.load(open("predictions.json"))["catches"]
    for o in out.values():
        got = "".join(c for c, l in zip("TRCM", ("tools", "record", "clock", "mirror")) if l in o["found"])
        print(f"{o['group'][:4]} {o['id']:32} got {got:5} predicted {''.join(c for c in 'TRCM' if c in P[o['id']]):5} changed {dict(o['changed'])} err {len(o['errors'])}")
