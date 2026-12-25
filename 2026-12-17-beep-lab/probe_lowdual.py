"""Dev-only probe (4:17 run, Dec 18): short low dual tones (both parts 350-600 Hz) as beeps, and the US dial tone
(350+440 Hz, continuous) as a negative. Frozen v3.4, phone channel, 4 draws per pair. Usage: python -I probe_lowdual.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from beeplab import detect, tones, phone

SR = 16000
def run(x, seed):
    y = phone.channel(np.concatenate([np.zeros(SR // 2), x, np.zeros(SR // 2)]).astype(np.float32), SR, np.random.default_rng(seed))
    return [e for e in detect.detect(y, SR) if e["type"] == "beep_start"]

out = {"pairs": []}
for f1, f2 in [(350, 440), (400, 450), (440, 480), (480, 620), (400, 500), (500, 600)]:
    found = 0
    for k in range(4):
        dur = 0.25 + 0.1 * k
        ev = run(tones.dual(f1, f2, dur, SR), [41, f1, f2, k]); found += any(abs(e["t"] - 0.5) <= 0.15 for e in ev)
    out["pairs"].append({"f1": f1, "f2": f2, "found": found, "n": 4})
dial = [len(run(tones.dual(350, 440, d, SR), [42, int(d)])) for d in (3.0, 5.0, 8.0)]
out["dial_tone_triggers"] = {"3s": dial[0], "5s": dial[1], "8s": dial[2]}
print(json.dumps(out))
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "probe_lowdual_dev.json"), "w"), indent=1)
