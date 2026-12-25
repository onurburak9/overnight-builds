"""Replay calls through the stage machine: per-turn categories from the transcript stand-in, beep events from
the detector, speech start/end from the script phrases. Compares LiveKit-like (speak after 1.5 s silence) with
beep-gated (our addition) on vm-beep calls: clip % (message starts before the beep ends, TTS 0.3 s).
Usage: python -I eval_stages.py <split>"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, soundfile as sf
from beeplab import classify, detect, policies
from beeplab.stages import AMDStages

ROOT = os.path.dirname(os.path.abspath(__file__))

def replay(c, ev, wait_for_beep, step=0.02, tts=0.3, restart=False):
    s = AMDStages(wait_for_beep=wait_for_beep, **({"grace": 0.0, "restart_on_beep": True} if restart else {}))
    start = None
    r = classify.transcript(c["phrases"])
    cat = {"machine-vm": "machine-vm", "human": "human", "unavailable": "machine-unavailable", "notsure": "uncertain"}[r["label"]]
    beeps = [e for e in policies.beep_end_events(ev, c["phrases"][-1]["t1"])]
    sched = [(p["t0"], "speech_start") for p in c["phrases"]] + [(p["t1"], "speech_end") for p in c["phrases"]]
    sched += [(b["at"], "beep") for b in beeps[:1]]
    sched.sort()
    t = 0.0; k = 0; turn_done = False
    while t < c["dur"]:
        while k < len(sched) and sched[k][0] <= t:
            s.audio(sched[k][1], sched[k][0]); k += 1
        if not turn_done and t >= r["t"]:
            s.turn(cat, c["phrases"][-1]["t1"]); turn_done = True
        a = s.tick(t)
        if a == "leave_voicemail":
            start = t + tts
            if not restart: return start
        elif a == "restart_voicemail":
            return t + tts
        t += step
    return start

if __name__ == "__main__":
    split = sys.argv[1]; d = os.path.join(ROOT, "data", split)
    T = [c for c in json.load(open(os.path.join(d, "truth.json"))) if c["label"] == "vm-beep"]
    res = {}
    for wfb, rs in ((False, False), (True, False), (True, True)):
        clip = []; dead = []
        for c in T:
            x, sr = sf.read(os.path.join(d, c["id"] + ".wav"), dtype="float32")
            st = replay(c, detect.detect(x, sr), wfb, restart=rs)
            if st is None: continue
            clip.append(st < c["beep"]["t1"]); dead.append(max(0, st - c["beep"]["t1"]))
        res["beep_restart" if rs else ("beep_gated" if wfb else "livekit_like")] = {"n": len(clip), "clip": round(float(np.mean(clip)), 3), "dead_air_median": round(float(np.median(dead)), 2)}
    print(res); json.dump(res, open(os.path.join(ROOT, "results", f"stages_{split}.json"), "w"))
