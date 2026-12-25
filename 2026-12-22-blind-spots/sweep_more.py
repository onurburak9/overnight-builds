"""The 20 callers written from the source, by someone who didn't know the bugs: what do they reach?"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from blindspots.more_calls import CALLS
from blindspots.checks import run_all
from mutcheck import key
def one(a):
    from blindspots.run import run_call
    b, n = a; r = run_call(CALLS[n], edits=b["edits"]); s = dict(CALLS[n], want=CALLS[n]["want"] or {})
    w = CALLS[n]["want"]; ok = r["records"] == ([w] if w else [])
    f = run_all(r, s) if w else {}
    if w is None: f = {k: v for k, v in {"record": [] if ok else ["booked something nobody agreed to"]}.items()}
    return b["id"], n, key(r)[:3], ok, {k: v[0] for k, v in f.items() if v}
if __name__ == "__main__":
    bugs = [dict(b, group=g) for g in ("real", "invented", "organic") for b in json.load(open(f"bugs/{g}.json"))]
    J = [({"id": "clean", "edits": []}, n) for n in CALLS] + [(b, n) for b in bugs for n in CALLS]
    clean, out = {}, {}
    with ProcessPoolExecutor(4) as ex:
        for i, n, k, ok, f in ex.map(one, J, chunksize=6):
            if i == "clean": clean[n] = (k, ok, f); continue
            o = out.setdefault(i, {"changed": [], "found": {}})
            if k != clean[n][0]: o["changed"].append(n)
            for l in f:
                if l not in clean[n][2]: o["found"].setdefault(l, []).append(n)
    json.dump({"clean": {n: {"ok": c[1], "found": c[2]} for n, c in clean.items()}, "bugs": out}, open("more.json", "w"), indent=1)
    print("clean agent wrong on", [n for n, c in clean.items() if not c[1]])
    print({n: c[2] for n, c in clean.items() if c[2]})
    old = {r["id"] for r in json.load(open("results.json"))["bugs"] if not r["reached"]}
    for i in old: print("newly?", i, out[i])
    print("reached by the 20:", sum(bool(o["changed"]) for o in out.values()), "of", len(out))
