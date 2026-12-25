"""Pareto: clip % vs dead air vs no-beep wait for policy settings. Renders the gap-sweep calls once, keeps
detector events, then evaluates: lk silence S in 0.5..3 s, beep with fallback F in 2..5 s, and fused with
(promise wait P, plain fallback F). TTS 0.3 s. Also counts calls 'lost' when dead air exceeds a hang-up cutoff
(voicemail systems that stop recording after a silence; cutoff a parameter, default 5 s).
Usage: python -I eval_pareto.py <split> [n_per_gap]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
from beeplab import corpus, detect, policies

ROOT = os.path.dirname(os.path.abspath(__file__))
GAPS = [round(g, 2) for g in np.arange(0, 3.01, 0.25)]

def calls(split, n, seed=505):
    rng = np.random.default_rng(seed); out = []
    for g in GAPS:
        for k in range(n):
            far, tr = corpus.build_call(4 * k + 1, np.random.default_rng([seed, k]), split, gap=g)  # paired: call k is the same at every gap
            out.append((tr["phrases"], detect.detect(far, corpus.SR), tr["beep"]["t1"]))
    d = os.path.join(ROOT, "data", split); nb = []
    for c in json.load(open(os.path.join(d, "truth.json"))):
        if c["label"] == "vm-no-beep":
            x, sr = sf.read(os.path.join(d, c["id"] + ".wav"), dtype="float32")
            nb.append((c["phrases"], detect.detect(x, sr)))
    return out, nb

def evaluate(f, beep_calls, nb, tts=0.3, cutoff=5.0):
    st = np.array([f(p, e) + tts for p, e, _ in beep_calls]); b1 = np.array([b for *_, b in beep_calls])
    dead = np.maximum(0, st - b1)
    wait = np.array([f(p, e) + tts - p[-1]["t1"] for p, e in nb])
    return {"clip": round(float(np.mean(st < b1)), 3), "dead_air_median": round(float(np.median(dead[st >= b1])), 2) if (st >= b1).any() else None,
            "nobeep_wait_median": round(float(np.median(wait)), 2), "lost_after_cutoff": round(float(np.mean(dead > cutoff)), 3)}

if __name__ == "__main__":
    split = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    bc, nb = calls(split, n)
    pts = []
    for S in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
        pts.append({"policy": "lk_silence", "S": S, **evaluate(lambda p, e: policies.lk_silence(p, e, silence=S), bc, nb)})
    for F in (2.0, 2.5, 3.0, 3.5, 4.0, 5.0):
        pts.append({"policy": "beep_or_fallback", "F": F, **evaluate(lambda p, e: policies.beep(p, e, fallback=F), bc, nb)})
    for P in (3.0, 4.0, 5.0):
        for S in (1.5, 2.5):
            pts.append({"policy": "fused", "P": P, "S": S, **evaluate(lambda p, e: policies.fused(p, e, silence=S, promise_wait=P), bc, nb)})
    json.dump(pts, open(os.path.join(ROOT, "results", f"pareto_{split}.json"), "w"), indent=1)
    for q in pts: print(q)
