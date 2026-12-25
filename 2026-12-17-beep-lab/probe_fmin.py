"""Dev-only probe (4:17 run, Dec 18): what would lowering the detector's 350 Hz floor cost? Held-out 3 missed two
330-400 Hz 'low' beeps at 336-340 Hz. Runs the frozen v3.4 with fmin = 350 / 320 / 300 / 280 on the dev corpus
(recall, speech and all-source false triggers), on the beep-free negatives, and on synthetic low sines (dev
generator style, 300-345 Hz, through the phone channel). Note: the held-out 3 'low' shape spans 330-400 Hz, and
280 Hz reads the same as 300 Hz, likely because the phone band-pass starts at 300 Hz. Not a detector change: v3.4 stays frozen.
Usage: python -I probe_fmin.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from multiprocessing import Pool
import numpy as np, soundfile as sf
from beeplab import detect, negatives, tones, phone
import eval_beep

FMINS = [350.0, 320.0, 300.0, 280.0]

def one(fmin):
    orig = detect.detect
    detect.detect = lambda x, sr=16000, raw=False, **kw: orig(x, sr, raw=raw, fmin=fmin, **kw)
    r = eval_beep.run("dev"); neg = eval_beep.run_neg()
    rng = np.random.default_rng(31); found = 0; N = 0
    for f in np.arange(300, 346, 5):
        for k in range(4):
            sr = 16000; dur = float(rng.uniform(0.25, 0.6))
            x = np.concatenate([np.zeros(sr // 2), tones.sine(float(f), dur, sr), np.zeros(sr // 2)]).astype(np.float32)
            y = phone.channel(x, sr, np.random.default_rng([31, int(f), k]), loss=0.0)
            ev = detect.detect(y, sr); N += 1
            found += any(e["type"] == "beep_start" and abs(e["t"] - 0.5) <= 0.15 for e in ev)
    return {"fmin": fmin, "dev_hits": r["hits"], "dev_beeps": r["beep_calls"], "speech_fa_10min": round(r["speech_false_per_10min"], 2),
            "all_fa_10min": round(r["all_false_per_10min"], 2), "neg": neg["false_triggers"], "neg_per_10min": round(neg["per_10min"], 2),
            "low_sines_found": found, "low_sines_n": N}

if __name__ == "__main__":
    with Pool(4) as p: out = p.map(one, FMINS)
    for o in out: print(o)
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "probe_fmin_dev.json"), "w"), indent=1)
