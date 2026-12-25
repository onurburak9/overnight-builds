"""Beep detector eval: recall (onset within 150 ms) on vm-beep calls, false triggers per 10 min on
everything else (speech-only parts of calls + negatives). Usage: python -I eval_beep.py <split> [--neg]"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
from beeplab import detect, negatives

def run(split):
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", split)
    truth = json.load(open(os.path.join(d, "truth.json")))
    hit = miss = 0; fa = 0; fa_min = 0.0; errs = []; misses = []; fa_by = {}
    t_cpu = 0.0; n_frames = 0; sit_n = sit_hit = sit_fa_human = 0; sit_lat = []
    for c in truth:
        x, sr = sf.read(os.path.join(d, c["id"] + ".wav"), dtype="float32")
        t0 = time.process_time(); ev = detect.detect(x, sr); t_cpu += time.process_time() - t0; n_frames += len(x) // 320
        starts = [e["t"] for e in ev if e["type"] == "beep_start"]
        sit_spans = [(e["t0"] - 0.05, e["t1"] + 0.05) for e in c["events"] if e["type"] == "sit"]
        notif = [(e["t0"] - 0.05, e["t1"] + 0.05) for e in c["events"] if e["type"] == "notification"]
        sit_true = [e for e in c["events"] if e["type"] == "sit"]
        sit_det = [e for e in ev if e["type"] == "sit"]
        if sit_true:
            sit_n += 1
            if sit_det: sit_hit += 1; sit_lat.append(sit_det[0]["at"] - sit_true[0]["t0"])
        elif c["label"] == "human" and sit_det:
            sit_fa_human += 1
        b = c["beep"]
        if b:
            ok = [s for s in starts if abs(s - b["t0"]) <= 0.15]
            if ok: hit += 1; errs.append(ok[0] - b["t0"])
            else: miss += 1; misses.append((c["id"], b["shape"], round(b["freq"]), round(b["dur"], 2)))
        for s in starts:
            if b and b["t0"] - 0.15 <= s <= b["t1"]: continue
            if any(a <= s <= z for a, z in sit_spans): kind = "sit_tone"
            elif any(a <= s <= z for a, z in notif): kind = "notification"
            else: kind = "speech"
            fa_by[kind] = fa_by.get(kind, 0) + 1
            if kind == "speech": fa += 1
        fa_min += (c["dur"] - ((b["t1"] - b["t0"]) if b else 0)) / 60
    n = hit + miss; z = 1.96; ph = hit / max(1, n)
    w = ((ph + z*z/(2*n) - z*np.sqrt(ph*(1-ph)/n + z*z/(4*n*n))) / (1 + z*z/n), (ph + z*z/(2*n) + z*np.sqrt(ph*(1-ph)/n + z*z/(4*n*n))) / (1 + z*z/n)) if n else (None, None)
    nonsit = sum(v for k, v in fa_by.items() if k != "sit_tone")
    return {"split": split, "calls": len(truth), "beep_calls": n, "hits": hit, "recall": ph,
            "recall_wilson95": [round(float(w[0]), 3), round(float(w[1]), 3)] if n else None,
            # A2 as written counts every beep-free source; SIT tones are excluded here because SIT has its own
            # detector path and _vm_beeps() drops beeps inside a SIT (review H1, Dec 18)
            "all_false_per_10min": nonsit / fa_min * 10,
            "sit": {"calls": sit_n, "found": sit_hit, "latency_s_median": round(float(np.median(sit_lat)), 2) if sit_lat else None,
                    "triggers_on_human_calls": sit_fa_human},
            "onset_err_ms_median": float(np.median(np.abs(errs)) * 1000) if errs else None,
            "false_triggers_by_source": fa_by, "speech_false_per_10min": fa / fa_min * 10, "minutes": fa_min,
            "us_per_frame": t_cpu / max(1, n_frames) * 1e6, "misses": misses}

def run_neg():
    clips, total = negatives.build()
    by = {}
    for name, x in clips:
        n = sum(1 for e in detect.detect(x, 16000) if e["type"] == "beep_start")
        by[name] = by.get(name, 0) + n
    return {"negative_minutes": total, "false_triggers": by, "per_10min": sum(by.values()) / total * 10}

if __name__ == "__main__":
    r = run(sys.argv[1])
    if "--neg" in sys.argv: r["negatives"] = run_neg()
    print(json.dumps(r, indent=1))
