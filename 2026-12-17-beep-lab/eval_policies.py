"""Gap sweep: vm-beep calls rendered with the greeting->beep gap fixed at 0..3 s (the split's own voices and beep synth),
plus the vm-no-beep calls of a split. For each policy and TTS first-audio latency: clip % (message audio
starts before the beep ends) and dead air (s of silence between beep end, or speech end with no beep, and
message audio). Usage: python -I eval_policies.py [n_per_gap] [split] [max_gap]
max_gap > 3 writes policies_<split>_gap<max>.json (a wider gap range: a labelled assumption, not a measured distribution)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
from beeplab import corpus, detect, policies

ROOT = os.path.dirname(os.path.abspath(__file__))
GAPS = [round(g, 2) for g in np.arange(0, 3.01, 0.25)]
TTS = [0.15, 0.3, 0.45, 0.6]

def sweep(n_per_gap=16, seed=505, split="dev"):
    rng = np.random.default_rng(seed)
    rows = []
    for g in GAPS:
        for k in range(n_per_gap):
            far, tr = corpus.build_call(4 * k + 1, np.random.default_rng([seed, k]), split, gap=g)  # paired: call k is the same at every gap
            ev = detect.detect(far, corpus.SR)
            for name, pol in policies.POLICIES.items():
                extra = {"restarted": policies.restarted(tr["phrases"], ev, fallback=1.5 if name.endswith("1.5s") else 3.5)} if name.startswith("beep_restart") else {}
                rows.append({**extra, "gap": g, "policy": name, "decide": pol(tr["phrases"], ev),
                             "beep_t1": tr["beep"]["t1"], "beep_shape": tr["beep"]["shape"], "id": f"g{g}-{k}"})
    return rows

def nobeep(split="dev"):
    d = os.path.join(ROOT, "data", split); T = json.load(open(os.path.join(d, "truth.json")))
    rows = []
    for c in T:
        if c["label"] != "vm-no-beep": continue
        x, sr = sf.read(os.path.join(d, c["id"] + ".wav"), dtype="float32"); ev = detect.detect(x, sr)
        for name, pol in policies.POLICIES.items():
            rows.append({"policy": name, "decide": pol(c["phrases"], ev), "speech_end": c["phrases"][-1]["t1"], "id": c["id"]})
    return rows

def summarise(rows, nb):
    out = {}
    for name in policies.POLICIES:
        out[name] = {}
        for tts in TTS:
            curve = []
            for g in GAPS:
                rr = [r for r in rows if r["policy"] == name and r["gap"] == g]
                st = np.array([r["decide"] + tts for r in rr]); b1 = np.array([r["beep_t1"] for r in rr])
                clip = st < b1; n = len(st); ph = float(np.mean(clip)); z = 1.96
                lo = (ph + z*z/(2*n) - z*np.sqrt(ph*(1-ph)/n + z*z/(4*n*n))) / (1 + z*z/n)
                hi = (ph + z*z/(2*n) + z*np.sqrt(ph*(1-ph)/n + z*z/(4*n*n))) / (1 + z*z/n)
                # dead air over unclipped calls only (review M5: clipped calls used to count as 0 s), as eval_pareto does
                ok = ~clip
                curve.append({"gap": g, "clip": round(ph, 3), "clip_ci95": [round(float(lo), 3), round(float(hi), 3)], "n": n,
                              "dead_air": round(float(np.median(st[ok] - b1[ok])), 2) if ok.any() else None, "n_unclipped": int(ok.sum())})
            nbr = [r for r in nb if r["policy"] == name]
            out[name][str(tts)] = {"curve": curve,
                                   "clip_all_gaps": round(float(np.mean([c["clip"] for c in curve])), 3),
                                   "nobeep_wait_median": round(float(np.median([r["decide"] + tts - r["speech_end"] for r in nbr])), 2)}
    return out

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 16
    split = sys.argv[2] if len(sys.argv) > 2 else "dev"
    gmax = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
    GAPS[:] = [round(g, 2) for g in np.arange(0, gmax + 0.01, 0.25 if gmax <= 3 else 0.5)]
    # review M4: heldoutB used to reuse heldout's seed, so its curves were a copy; fresh splits get their own seed
    rows = sweep(n, seed={"heldoutB": 909, "heldout2B": 808}.get(split, 505), split=split); nb = nobeep(split)
    s = summarise(rows, nb)
    json.dump({"gaps": GAPS, "tts": TTS, "summary": s, "rows": rows}, open(os.path.join(ROOT, "results", f"policies_{split}" + (f"_gap{int(gmax)}" if gmax > 3 else "") + ".json"), "w"), indent=0)
    for name, v in s.items():
        c = v["0.3"]
        print(name, "clip(all gaps, tts .3)", c["clip_all_gaps"], "no-beep wait", c["nobeep_wait_median"],
              " ".join(f"{p['gap']}:{p['clip']}/{p['dead_air']}" for p in c["curve"][::2]))
