"""Restart policies: how often the message restarts after a late beep, and how much agent speech is thrown away
(it plays before the recording starts, so the callee never hears it). Reads policies_<split>[_gap6].json rows.
Usage: python -I eval_restart.py"""
import json, os
import numpy as np
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
out = {}
for f in ("policies_dev.json", "policies_heldout.json", "policies_dev_gap6.json", "policies_heldout_gap6.json"):
    p = json.load(open(os.path.join(R, f))); rows = p["rows"]
    for fb, name in ((3.5, "beep_restart_3.5s"), (1.5, "beep_restart_1.5s")):
        base = {r["id"]: r for r in rows if r["policy"] == "lk_silence_1.5s"}   # lk decide = speech end + 1.5
        rr = [r for r in rows if r["policy"] == name]
        if not rr: continue
        se = {i: b["decide"] - 1.5 for i, b in base.items()}
        # review (Dec 18): count a restart only when the beep started after the fallback start (policies.restarted);
        # the old test (decision later than speech end + fallback) also counted beeps that began before the fallback
        rest = [r for r in rr if r["restarted"]] if "restarted" in rr[0] else [r for r in rr if r["decide"] > se[r["id"]] + fb + 1e-6]
        wasted = [r["decide"] - (se[r["id"]] + fb) for r in rest]
        out[f"{f[:-5]}:{name}"] = {"calls": len(rr), "restart_rate": round(len(rest) / len(rr), 3),
                                   "wasted_s_median": round(float(np.median(wasted)), 2) if wasted else 0.0}
print(json.dumps(out, indent=1)); json.dump(out, open(os.path.join(R, "restart.json"), "w"), indent=1)
