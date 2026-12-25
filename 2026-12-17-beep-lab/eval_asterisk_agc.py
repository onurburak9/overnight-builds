"""Is "Asterisk default calls almost every human a machine" an artefact of our AGC? Render the same dev calls
(seed-stable, same draws) through the phone channel with and without AGC and score Asterisk app_amd with its
default fixed silenceThreshold 256. Usage: python -I eval_asterisk_agc.py [n_calls]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from beeplab import corpus, classify, phone

TRUTH = {"human": "human", "vm-beep": "machine-vm", "vm-no-beep": "machine-vm", "unavailable": "unavailable"}

def run(n=80, seed=101):
    out = {}
    orig = phone.channel
    for agc in (True, False):
        phone.channel = lambda x, sr, rng, _o=orig, _a=agc, **kw: _o(x, sr, rng, use_agc=_a, **kw)
        rows = []
        for i in range(n):
            far, tr = corpus.build_call(i, np.random.default_rng([seed, i]), "dev")
            r = classify.asterisk(far, corpus.SR)
            floor = float(np.percentile([np.mean(np.abs(far[j:j + 320])) * 32768 for j in range(0, len(far) - 320, 320)], 10))
            rows.append({"label": tr["label"], "pred": r["label"], "ok": r["label"] == TRUTH[tr["label"]], "floor": floor})
        by = {lab: round(float(np.mean([r["ok"] for r in rows if r["label"] == lab])), 3) for lab in TRUTH}
        out["agc" if agc else "no_agc"] = {"accuracy": round(float(np.mean([r["ok"] for r in rows])), 3), "by_label": by,
            "noise_floor_mean_abs_p10_median": round(float(np.median([r["floor"] for r in rows])), 1)}
    phone.channel = orig
    return out

if __name__ == "__main__":
    r = run(int(sys.argv[1]) if len(sys.argv) > 1 else 80)
    print(json.dumps(r, indent=1))
    json.dump(r, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "asterisk_agc.json"), "w"), indent=1)
