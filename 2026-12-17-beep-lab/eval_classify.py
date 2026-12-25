"""Score classifiers per split: accuracy, critical errors (person <-> machine), notsure rate, time to decision.
Usage: python -I eval_classify.py <split> [...]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
from beeplab import classify

TRUTH = {"human": "human", "vm-beep": "machine-vm", "vm-no-beep": "machine-vm", "unavailable": "unavailable"}

def score(split):
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", split)
    T = json.load(open(os.path.join(d, "truth.json")))
    systems = {"asterisk_default": lambda x, sr, c: classify.asterisk(x, sr),
               "asterisk_adaptive": lambda x, sr, c: classify.asterisk(x, sr, adaptive=True),
               "transcript_rules": lambda x, sr, c: classify.transcript(c["phrases"]),
               "transcript_rules_v1_leaked": lambda x, sr, c: classify.transcript_v1(c["phrases"]),
               "transcript_strict": lambda x, sr, c: classify.transcript_strict(c["phrases"]),
               "tones_only": lambda x, sr, c: classify.tones(x, sr),
               "fused": lambda x, sr, c: classify.fused(x, sr, c["phrases"], speech=[(p["t0"], p["t1"]) for p in c["phrases"]]),
               "fused_v1": lambda x, sr, c: classify.fused(x, sr, c["phrases"])}
    out = {}
    per_call = {}
    for name, f in systems.items():
        rows = []
        for c in T:
            x, sr = sf.read(os.path.join(d, c["id"] + ".wav"), dtype="float32")
            r = f(x, sr, c); truth = TRUTH[c["label"]]
            crit = (truth == "human") != (r["label"] == "human") and r["label"] != "notsure"
            rows.append({"id": c["id"], "label": c["label"], "pred": r["label"], "t": r["t"], "why": r["why"],
                         "ok": r["label"] == truth, "critical": crit})
        per_call[name] = rows
        by = {}
        for lab in TRUTH:
            rr = [r for r in rows if r["label"] == lab]
            by[lab] = round(np.mean([r["ok"] for r in rr]), 3)
        out[name] = {"accuracy": round(np.mean([r["ok"] for r in rows]), 3), "by_label": by,
                     "critical": int(sum(r["critical"] for r in rows)), "notsure": round(np.mean([r["pred"] == "notsure" for r in rows]), 3),
                     "t_median_correct": round(float(np.median([r["t"] for r in rows if r["ok"]])), 2) if any(r["ok"] for r in rows) else None}
    return out, per_call

if __name__ == "__main__":
    for s in sys.argv[1:]:
        o, pc = score(s)
        res = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
        json.dump({"summary": o, "per_call": pc}, open(os.path.join(res, f"classify_{s}.json"), "w"), indent=1)
        print(s); [print(" ", k, v) for k, v in o.items()]
