"""python mutcheck.py bugs/NAME.json [bug_id ...]: does each bug load, and which calls does it change?
A change is any difference from the clean agent in what was played, said, booked or stored (seed 0)."""
import sys, json
from concurrent.futures import ProcessPoolExecutor
from blindspots.calls import CALLS

def key(r):
    ev = [(e["kind"], e.get("word") or e.get("text") or e.get("who") or str(e.get("args") or e.get("result") or ""))
          for e in r["events"] if e["kind"] in ("agent_word", "caller_start", "tool_start", "tool_end", "hangup", "cut")]
    t = [e["t"] for e in r["events"] if e["kind"] == "agent_word"]
    return ev, r["records"], [(h["type"], h.get("text"), h.get("interrupted")) for h in r["history"]], t

def one(a):
    from blindspots.run import run_call, load
    bug, n = a
    try:
        r = run_call(CALLS[n], edits=bug["edits"] if bug else None)
        return (bug or {}).get("id"), n, key(r), r["errors"]
    except Exception as e:
        return (bug or {}).get("id"), n, None, [repr(e)[:300]]

if __name__ == "__main__":
    bugs = json.load(open(sys.argv[1]))
    if sys.argv[2:]: bugs = [b for b in bugs if b["id"] in sys.argv[2:]]
    with ProcessPoolExecutor(3) as ex:
        clean = {n: k for _, n, k, _ in ex.map(one, [(None, n) for n in CALLS])}
        out = {}
        for i, n, k, err in ex.map(one, [(b, n) for b in bugs for n in CALLS], chunksize=4):
            o = out.setdefault(i, {"changed": [], "timing_only": [], "errors": []})
            if err: o["errors"].append((n, err[0]))
            if k is None: continue
            if k[:3] != clean[n][:3]: o["changed"].append(n)
            elif [round(a - b, 1) for a, b in zip(k[3], clean[n][3]) if abs(a - b) > 0.15]: o["timing_only"].append(n)
    for i, o in out.items(): print(i, json.dumps(o))
