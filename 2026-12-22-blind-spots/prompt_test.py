"""python prompt_test.py: the 20 callers written from the page's own prompt, against version 8 (and 1). Writes prompt_test/results.json."""
import json, sys
from concurrent.futures import ProcessPoolExecutor
def convert(c):
    rules = []
    for r in c["rules"]:
        q = {"hear": r["hear"]}
        if "parts" in r: q["parts"] = [tuple(p) for p in r["parts"]]
        elif r.get("say"): q["say"] = r["say"]
        if "after_s" in r: q |= {"during": True, "delay": r["after_s"]}
        if r.get("once"): q["once"] = True
        if r.get("hangup"): q["then_hangup"] = True
        rules.append(q)
    return dict(about=c["about"], want=c["want"], days=[], rules=rules, backend=c.get("backend", {}))
def one(a):
    import logging; logging.disable(logging.CRITICAL)
    from blindspots.run import run_call, timeline
    n, c, v = a; c = convert(c); r = run_call(c, version=v)
    return dict(call=n, version=v, about=c["about"], want=c["want"], records=r["records"], ok=r["records"] == ([c["want"]] if c["want"] else []), lines=[f"{t:.1f} {w}: {x}" for t, w, x in timeline(r)])
if __name__ == "__main__":
    C = json.load(open("prompt_test/callers.json"))
    with ProcessPoolExecutor(3) as ex: out = list(ex.map(one, [(n, c, v) for v in (1, 8) for n, c in C.items()]))
    json.dump(out, open("prompt_test/results.json", "w"), indent=1)
    for v in (1, 8): print("version", v, sum(o["ok"] for o in out if o["version"] == v), "of", len(C))
    for o in out:
        if o["version"] == 8 and not o["ok"]: print("\n##", o["call"], "|", o["about"], "\nwant", o["want"], "\ngot", o["records"], "\n" + "\n".join(o["lines"]))
