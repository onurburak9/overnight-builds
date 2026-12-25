"""Collect every result into results/results.json, the only file the page reads. Also picks the demo call:
the held-out vm-beep call where the 1.5 s silence policy started talking earliest before the beep ended,
and stores its timeline (waveform envelope at 50 ms, phrases, beep truth, detector events, policy starts)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
from beeplab import detect, policies, corpus

ROOT = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(ROOT, "results")
J = lambda n: json.load(open(os.path.join(R, n))) if os.path.exists(os.path.join(R, n)) else None

def timeline(split, cid, gap=None):
    d = os.path.join(ROOT, "data", split); T = {c["id"]: c for c in json.load(open(os.path.join(d, "truth.json")))}
    c = T[cid]; x, sr = sf.read(os.path.join(d, cid + ".wav"), dtype="float32")
    n = sr // 20
    env = [round(float(np.sqrt(np.mean(x[i:i + n] ** 2))), 4) for i in range(0, len(x) - n + 1, n)]
    ev = detect.detect(x, sr)
    starts = {k: round(f(c["phrases"], ev) + 0.3, 2) for k, f in policies.POLICIES.items()}
    return {"id": cid, "label": c["label"], "phrases": c["phrases"], "beep": c["beep"], "env_hop": 0.05, "env": env,
            "events": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in e.items()} for e in ev], "starts_tts03": starts}

def demo_pick(split="heldout"):
    d = os.path.join(ROOT, "data", split); T = json.load(open(os.path.join(d, "truth.json")))
    best = None
    for c in T:
        if c["label"] != "vm-beep": continue
        early = c["beep"]["t1"] - (policies.lk_silence(c["phrases"], []) + 0.3)
        if best is None or early > best[0]: best = (early, c["id"])
    return best[1]

if __name__ == "__main__":
    out = {"generated_by": "make_results.py", "synthetic": True,
           "beep": {k: J(f"beep_{k}_v33.json") for k in ("dev", "heldout", "heldout2")},   # v3.3 = v3.2 + wide-band path for fast high chirps
           "beep_fresh": {k: J(f"beep_{k}_v33.json") for k in ("heldoutB", "heldout2B")},   # fresh renders, 1:17 run: first and only look
           "beep_v32": {k: J(f"beep_{k}_v32.json") for k in ("dev", "heldout", "heldout2")},
           "beep_v2_stable": {k: J(f"beep_{k}_v2s.json") for k in ("dev", "heldout", "heldout2")},
           "beep_v31": {k: J(f"beep_{k}_v31.json") for k in ("dev", "heldout", "heldout2")},
           "asterisk_agc": J("asterisk_agc.json"),
           # Dec 18, 3:17 run (outside review): held-out 3 is the only true test set (new synth, scripts, voices;
           # scored once). heldout/heldout2 informed tuning: the page calls them validation.
           "test_heldout3": {"beep": J("beep_heldout3_v33.json"), "classify": (J("classify_heldout3.json") or {}).get("summary"),
                             "stt_noise": J("stt_noise_heldout3.json")},
           "negatives_v2": (J("beep_dev_v34.json") or {}).get("negatives"),
           "beep_v1": {k: J(f"beep_{k}_v1.json") for k in ("heldout", "heldout2")},
           "classify": {k: (J(f"classify_{k}.json") or {}).get("summary") for k in ("dev", "heldout", "heldout2", "heldoutB", "heldout2B")},
           "policies": {k: (J(f"policies_{k}.json") or {}).get("summary") for k in ("dev", "heldout", "heldoutB")},
           "policies_gap6": {k: (J(f"policies_{k}_gap6.json") or {}).get("summary") for k in ("dev", "heldout")},
           "gaps6": (J("policies_dev_gap6.json") or {}).get("gaps"), "restart": J("restart.json"), "echo_heldout": J("echo_heldout.json"), "refsub": {"dev": J("refsub_dev.json"), "fresh": J("refsub_fresh.json"), "hard": J("refsub_hard.json"), "stream": J("refsub_stream.json"), "streamfresh": J("refsub_streamfresh.json"), "hardstream": J("refsub_hardstream.json"), "win128dev": J("refsub_win128dev.json"), "win128fresh": J("refsub_win128fresh.json")},
           "gaps": (J("policies_dev.json") or {}).get("gaps"), "tts": (J("policies_dev.json") or {}).get("tts"),
           "stt_noise": {"dev": J("stt_noise_dev.json"), "heldout": J("stt_noise_heldout.json")},
           "stages": {k: J(f"stages_{k}.json") for k in ("dev", "heldout")},
           "pareto": {k: J(f"pareto_{k}.json") for k in ("dev", "heldout")},
           "cutoff": {k: J(f"cutoff_{k}.json") for k in ("dev", "heldout")}}
    demo = demo_pick(); out["demo"] = timeline("heldout", demo)
    json.dump(out, open(os.path.join(R, "results.json"), "w"))
    print("demo", demo, out["demo"]["label"], out["demo"]["starts_tts03"], "beep", out["demo"]["beep"] and round(out["demo"]["beep"]["t0"], 2), "size", os.path.getsize(os.path.join(R, "results.json")))
