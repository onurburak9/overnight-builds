"""Listen-and-restart under the agent's own echo. The agent's message (Piper, a voice not in any split) starts at
speech end + 1.5 s + 0.3 s TTS and leaks into the inbound audio at `echo_db` relative to the greeting's RMS (residual
echo after echo cancellation; real AEC leaves roughly -20 to -40 dB). Counts, for vm-beep calls with late beeps
(gap 2-5 s, so the beep plays while the agent talks), how often the detector still finds the beep (restart happens)
and, for vm-no-beep calls, false restarts. Dev only. Usage: python -I eval_echo.py [n_per_gap]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from beeplab import corpus, detect, policies, tts, phone

AGENT_SPK = 899   # not in DEV_SPEAKERS (multiples of 37) or HO_SPEAKERS (11 + 113k)
MSG = ("Hi, this is Sam from the clinic calling about your appointment on Thursday. "
       "Please call us back at your convenience so we can confirm the time. Thank you, and have a good day.")

def agent_audio():
    x, sr = tts.say(MSG, AGENT_SPK)
    return phone.resample(x, sr, corpus.SR)

def with_echo(far, tr, msg, echo_db):
    se = tr["phrases"][-1]["t1"]; i = int((se + 1.8) * corpus.SR)
    y = far.copy(); g = np.sqrt(np.mean(far[int(tr["phrases"][0]["t0"] * corpus.SR):int(se * corpus.SR)] ** 2) + 1e-9)
    m = msg / (np.sqrt(np.mean(msg ** 2)) + 1e-9) * g * 10 ** (echo_db / 20)
    n = min(len(m), len(y) - i)
    if n > 0: y[i:i + n] += m[:n]
    return y

def run(n=6, seed=707):
    msg = agent_audio(); out = {}
    for db in (None, -30, -20, -10, -5, 0):
        found = tot = 0; clip = 0
        for g in (2.0, 3.0, 4.0, 5.0):
            for k in range(n):
                far, tr = corpus.build_call(4 * k + 1, np.random.default_rng([seed, k]), "dev", gap=g)
                y = far if db is None else with_echo(far, tr, msg, db)
                ev = detect.detect(y, corpus.SR)
                tot += 1
                found += any(abs(e["t"] - tr["beep"]["t0"]) <= 0.15 for e in ev if e["type"] == "beep_start")
                clip += policies.beep_restart(tr["phrases"], ev, fallback=1.5) + 0.3 < tr["beep"]["t1"]
        fr = nb = 0
        for k in range(n * 2):
            far, tr = corpus.build_call(4 * k + 2, np.random.default_rng([seed + 1, k]), "dev")
            y = far if db is None else with_echo(far, tr, msg, db)
            ev = detect.detect(y, corpus.SR); nb += 1; fr += policies.restarted(tr["phrases"], ev, fallback=1.5)
        out["none" if db is None else str(db)] = {"late_beeps": tot, "beep_found": round(found / tot, 3), "clip": round(clip / tot, 3),
                                                  "nobeep_calls": nb, "false_restarts": fr}
        print(out, flush=True)
    return out

if __name__ == "__main__":
    r = run(int(sys.argv[1]) if len(sys.argv) > 1 else 6)
    json.dump(r, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "echo_dev.json"), "w"), indent=1)
