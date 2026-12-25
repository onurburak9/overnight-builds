"""Wider listen-and-restart check (1:17 run, Dec 18). Like eval_echo.py, but on the frozen HELD-OUT beep shapes
(held-out 1 and 2 synths, new seed 717, so these draws are new to the frozen v3.3 detector), 10 distinct calls per gap
(gaps 2/3/4/5 s, so the beep plays while the agent talks), beeps made quieter after the line (0 / -6 / -12 dB), and four
echo conditions: none, -20 dB, -10 dB, and -10 dB "AEC residue" (the agent audio delayed 150 ms and soft-clipped, a rough
stand-in for non-linear echo an echo canceller leaves). No-beep calls (20 per split) count false restarts.
Usage: python -I eval_echo2.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from multiprocessing import Pool
from beeplab import corpus, detect, policies
from eval_echo import agent_audio

SEED = 717; GAPS = (2.0, 3.0, 4.0, 5.0); N = 10
ECHO = {"none": None, "-20 dB": (-20, False), "-10 dB": (-10, False), "-10 dB AEC residue": (-10, True)}
BEEP_DB = (0, -6, -12)

def echo(far, tr, msg, db, nonlinear):
    se = tr["phrases"][-1]["t1"]; start = se + 1.8 + (0.15 if nonlinear else 0.0); i = int(start * corpus.SR)
    g = np.sqrt(np.mean(far[int(tr["phrases"][0]["t0"] * corpus.SR):int(se * corpus.SR)] ** 2) + 1e-9)
    m = msg / (np.sqrt(np.mean(msg ** 2)) + 1e-9)
    if nonlinear: m = np.tanh(2.5 * m) / np.tanh(2.5)        # soft clipping adds harmonics
    m = m / (np.sqrt(np.mean(m ** 2)) + 1e-9) * g * 10 ** (db / 20)
    y = far.copy(); n = min(len(m), len(y) - i)
    if n > 0: y[i:i + n] += m[:n]
    return y

def quieter(far, tr, bdb):
    if not bdb: return far
    y = far.copy(); a, b = int((tr["beep"]["t0"] - 0.02) * corpus.SR), int((tr["beep"]["t1"] + 0.02) * corpus.SR)
    y[a:b] *= 10 ** (bdb / 20)
    return y

def one_split(split):
    msg = agent_audio()
    beeps = [corpus.build_call(4 * k + 1, np.random.default_rng([SEED, gi, k]), split, gap=g) for gi, g in enumerate(GAPS) for k in range(N)]
    nob = [corpus.build_call(4 * k + 2, np.random.default_rng([SEED + 1, k]), split) for k in range(2 * N)]
    out = {}
    for name, e in ECHO.items():
        for bdb in BEEP_DB:
            found = clip = 0; misses = []
            for far, tr in beeps:
                y = quieter(far, tr, bdb)
                if e: y = echo(y, tr, msg, *e)
                ev = detect.detect(y, corpus.SR)
                ok = any(abs(x["t"] - tr["beep"]["t0"]) <= 0.15 for x in ev if x["type"] == "beep_start"); found += ok
                if not ok: misses.append(tr["beep"]["shape"])
                clip += policies.beep_restart(tr["phrases"], ev, fallback=1.5) + 0.3 < tr["beep"]["t1"]
            fr = 0
            if bdb == 0:
                for far, tr in nob:
                    y = far if not e else echo(far, tr, msg, *e)
                    fr += policies.restarted(tr["phrases"], detect.detect(y, corpus.SR), fallback=1.5)
            out[f"{name}|{bdb}"] = {"late_beeps": len(beeps), "beep_found": found, "clip": clip, "misses": misses,
                                    **({"nobeep_calls": len(nob), "false_restarts": fr} if bdb == 0 else {})}
    return split, out

if __name__ == "__main__":
    with Pool(2) as p: res = dict(p.map(one_split, ["heldout", "heldout2"]))
    for s, o in res.items():
        print(s)
        for k, v in o.items(): print(" ", k, v["beep_found"], "/", v["late_beeps"], "clip", v["clip"], "fr", v.get("false_restarts"), v["misses"])
    json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "echo_heldout.json"), "w"), indent=1)
