"""Stress the transcript stand-in with an STT error model: each word dropped or replaced with probability `wer`
(half each), and the first word of the call cut with probability 0.3 (STT warm-up). Reports accuracy and critical
errors of transcript rules and fused per WER, averaged over 5 seeds. Usage: python -I eval_stt_noise.py <split>"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
from beeplab import classify, detect

TRUTH = {"human": "human", "vm-beep": "machine-vm", "vm-no-beep": "machine-vm", "unavailable": "unavailable"}
FILL = ["the", "a", "uh", "to", "and", "call", "now", "you", "is", "on"]

def noisy(phrases, wer, rng):
    out = []
    for k, p in enumerate(phrases):
        w = p["text"].split()
        if k == 0 and w and rng.random() < 0.3:
            w = w[1:]
        ww = []
        for x in w:
            u = rng.random()
            if u < wer / 2: continue
            ww.append(FILL[int(rng.integers(len(FILL)))] if u < wer else x)
        if ww:
            out.append({**p, "text": " ".join(ww)})
    return out

def run(split, wers=(0.0, 0.1, 0.2, 0.3), seeds=5):
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", split)
    T = json.load(open(os.path.join(d, "truth.json")))
    audio = {c["id"]: sf.read(os.path.join(d, c["id"] + ".wav"), dtype="float32")[0] for c in T}
    res = {}
    for wer in wers:
        acc = {"transcript_rules": [], "fused": []}; crit = {"transcript_rules": [], "fused": []}
        for s in range(seeds):
            rng = np.random.default_rng(1000 + s)
            for name in acc:
                ok = cr = 0
                for c in T:
                    ph = noisy(c["phrases"], wer, rng)
                    r = classify.transcript(ph) if name == "transcript_rules" else classify.fused(audio[c["id"]], 16000, ph, speech=[(p["t0"], p["t1"]) for p in c["phrases"]])
                    t = TRUTH[c["label"]]
                    ok += r["label"] == t; cr += (t == "human") != (r["label"] == "human") and r["label"] != "notsure"
                acc[name].append(ok / len(T)); crit[name].append(cr)
        res[str(wer)] = {k: {"accuracy": round(float(np.mean(v)), 3), "critical_mean": round(float(np.mean(crit[k])), 1)} for k, v in acc.items()}
    return res

if __name__ == "__main__":
    r = run(sys.argv[1]); print(json.dumps(r))
    json.dump(r, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", f"stt_noise_{sys.argv[1]}.json"), "w"), indent=1)
