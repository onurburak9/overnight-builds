"""python late.py [version ...]: a slow look-up and a caller who says "Okay, I'll wait" at different moments. How often is the visit still booked right?
Writes late.json. REAL=1 runs three of them on the ordinary clock."""
import copy, json, os, sys
from concurrent.futures import ProcessPoolExecutor
from blindspots.calls import CALLS
FIND = [2.5, 4.0, 6.0, 8.0]   # seconds the look-up takes
SPEAK = [0.5, 1.5, 2.5, 3.5, 4.5, 5.5]  # seconds after "let me check that day" when the caller speaks
SAYS = ["Okay, I'll wait.", "Hello, are you there?"]
def one(a):
    import logging; logging.disable(logging.CRITICAL)
    from blindspots.run import run_call, timeline
    v, f, s, say = a
    c = copy.deepcopy(CALLS["plain"]); c["backend"] = {"find_s": f}
    c["rules"] = [{"hear": r"check that day", "say": say, "during": True, "delay": s, "once": True}, *c["rules"]]
    r = run_call(c, version=v, real_time=bool(os.environ.get("REAL")))
    t = timeline(r); spoke = next((x[0] for x in t if x[1] == "caller" and x[2] == say), None); done = next((x[0] for x in t if x[1] == "tool_end"), None)
    return dict(version=v, find_s=f, speak=s, say=say, ok=r["records"] == [c["want"]], during=spoke is not None and done is not None and spoke < done,
                empty=any("have on Tuesday" in x[2] for x in t), lines=[f"{x[0]:.1f} {x[1]}: {x[2]}" for x in t])
if __name__ == "__main__":
    vs = [int(x) for x in sys.argv[1:]] or [1, 7, 8]
    jobs = [(v, f, s, y) for v in vs for f in FIND for s in SPEAK for y in SAYS if s < f]
    if os.environ.get("REAL"): jobs = [(v, 6.0, 2.5, SAYS[0]) for v in vs]
    with ProcessPoolExecutor(3) as ex: out = list(ex.map(one, jobs))
    json.dump(out, open("late_real.json" if os.environ.get("REAL") else "late.json", "w"), indent=1)
    for v in vs:
        x = [o for o in out if o["version"] == v]; d = [o for o in x if o["during"]]
        print("version", v, "spoke during the look-up:", len(d), "booked right", sum(o["ok"] for o in d), "empty offer", sum(o["empty"] for o in d), "| others", sum(o["ok"] for o in x if not o["during"]), "of", len(x) - len(d))
        for o in [o for o in d if not o["ok"]][:1]: print("\n".join("   " + l for l in o["lines"][:14]))
