"""Hang-up cutoff sweep (Queue A4, 4:17 run Dec 18): some voicemail systems stop recording, or hang up, after a stretch
of silence following the beep. For each start policy, over paired gap-sweep calls with greeting-to-beep gaps 0-6 s
(an assumption: the real distribution is unknown), report the share of beep calls whose dead air (beep end to message
start, TTS first audio 0.3 s) exceeds a cutoff C, for C in 1..6 s, next to the clip rate. A clipped call (message
started before the beep ended) is counted as clipped, never as lost; "lost" is a share of all beep calls.
Usage: python -I eval_cutoff.py <split> [n_per_gap]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from beeplab import corpus, detect, policies

ROOT = os.path.dirname(os.path.abspath(__file__))
GAPS = [round(g, 2) for g in np.arange(0, 6.01, 0.5)]
CUTOFFS = [1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0]
POL = {
    "lk_silence_1.5s": lambda p, e: policies.lk_silence(p, e, silence=1.5),
    "fixed_3s": lambda p, e: policies.fixed(p, e, delay=3.0),
    "beep_or_3.5s": lambda p, e: policies.beep(p, e, fallback=3.5),
    "beep_or_6s": lambda p, e: policies.beep(p, e, fallback=6.0),
    "beep_restart_1.5s": lambda p, e: policies.beep_restart(p, e, fallback=1.5),
}

def nn(f, d):
    return None if np.all(np.isnan(d)) else round(float(f(d)), 2)

def wilson(k, n, z=1.96):
    if n == 0: return None
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5
    return [round((c - h) / d, 3), round((c + h) / d, 3)]

if __name__ == "__main__":
    split = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 6; seed = 515
    calls = []
    for g in GAPS:
        for k in range(n):
            far, tr = corpus.build_call(4 * k + 1, np.random.default_rng([seed, k]), split, gap=g)
            calls.append((g, tr["phrases"], detect.detect(far, corpus.SR), tr["beep"]["t1"]))
    out = {"split": split, "n_per_gap": n, "gaps": GAPS, "cutoffs": CUTOFFS, "tts_first_audio": 0.3, "seed": seed, "policies": {}}
    for name, f in POL.items():
        st = np.array([f(p, e) + 0.3 for _, p, e, _ in calls]); b1 = np.array([b for *_, b in calls])
        clip = st < b1; dead = np.where(clip, np.nan, st - b1); N = len(calls)
        lost = {str(c): round(float(np.mean(~clip & (st - b1 > c))), 3) for c in CUTOFFS}
        lost_ci = {str(c): wilson(int(np.sum(~clip & (st - b1 > c))), N) for c in CUTOFFS}
        by_gap = []
        for g in GAPS:
            m = np.array([c[0] == g for c in calls])
            by_gap.append({"gap": g, "clip": round(float(np.mean(clip[m])), 3),
                           "dead_air_median": None if np.all(np.isnan(dead[m])) else round(float(np.nanmedian(dead[m])), 2)})
        out["policies"][name] = {"clip": round(float(np.mean(clip)), 3), "clip_ci95": wilson(int(clip.sum()), N), "n": N,
            "dead_air_median": nn(np.nanmedian, dead), "dead_air_p90": nn(lambda d: np.nanpercentile(d, 90), dead),
            "dead_air_max": nn(np.nanmax, dead), "lost": lost, "lost_ci95": lost_ci, "by_gap": by_gap}
        print(name, out["policies"][name]["clip"], out["policies"][name]["dead_air_median"], out["policies"][name]["dead_air_p90"], lost)
    json.dump(out, open(os.path.join(ROOT, "results", f"cutoff_{split}.json"), "w"), indent=1)
