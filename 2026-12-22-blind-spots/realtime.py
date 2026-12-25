"""python realtime.py CALL [bug_id]: one call on the ordinary clock, to confirm what virtual time showed."""
import sys, json
from blindspots.run import run_call, timeline
from blindspots.calls import CALLS
from blindspots.more_calls import CALLS as MORE
from blindspots.checks import run_all
c = {**MORE, **CALLS}[sys.argv[1]]
bugs = {b["id"]: b["edits"] for g in ("real", "invented", "organic", "extra") for b in json.load(open(f"bugs/{g}.json"))}
r = run_call(c, edits=bugs.get(sys.argv[2]) if sys.argv[2:] else None, real_time=True)
print("==", sys.argv[1:], run_all(r, dict(c, want=c["want"] or {})))
print("  cut-off history:", [h["text"] for h in r["history"] if h.get("interrupted")])
for t, w, x in timeline(r):
    if w in ("agent", "caller") and "-v" in sys.argv: print(f"  {t:7.2f} {w:7} {x}")
