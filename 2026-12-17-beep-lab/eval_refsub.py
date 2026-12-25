"""Does reference-aware echo suppression (beeplab/refsub.py) bring back beeps lost under the agent's echo?
Usage: python -I eval_refsub.py hard           (frozen over=2.0 on a harder echo path: codec + room + clipping, seed 757)
       python -I eval_refsub.py dev            (tuning: dev beep shapes, seed 737, sweeps `over`)
       python -I eval_refsub.py fresh <over>   (one look: held-out 1+2 shapes, NEW seed 747, frozen settings)"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from multiprocessing import Pool
from beeplab import corpus, detect, policies, refsub, phone
from eval_echo import agent_audio
from eval_echo2 import echo, quieter, GAPS

CONDS = [("none", None, 0), ("-20 dB", (-20, False), -12), ("-10 dB", (-10, False), 0), ("-10 dB", (-10, False), -6),
         ("-10 dB AEC residue", (-10, True), 0), ("-10 dB AEC residue", (-10, True), -6)]

def hard_path(msg, rt60, seed=0):
    """A harder echo path: the agent audio goes through a band-pass + mu-law round trip (phone codec), a synthetic room
    impulse response (direct path + exponentially decaying noise tail, given RT60), and mild soft clipping."""
    rng = np.random.default_rng(seed); sr = corpus.SR
    x = phone.mulaw_roundtrip(phone.bandpass(msg, sr))
    n = int(rt60 * sr); t = np.arange(n) / sr
    h = rng.standard_normal(n) * np.exp(-6.9 * t / rt60) * 0.3; h[0] = 1.0
    y = np.convolve(x, h)[:len(x)]
    y = np.tanh(2.0 * y / (np.max(np.abs(y)) + 1e-9)).astype(np.float32)
    return y

def ref_for(tr, msg, n):
    r = np.zeros(n, np.float32); i = int((tr["phrases"][-1]["t1"] + 1.8) * corpus.SR); k = min(len(msg), n - i)
    m = msg / (np.sqrt(np.mean(msg ** 2)) + 1e-9) * 0.1
    if k > 0: r[i:i + k] = m[:k]
    return r

def clean(y, tr, msg, over):
    ref = ref_for(tr, msg, len(y)); st = tr["phrases"][-1]["t1"] + 1.8
    if isinstance(over, str):   # "s2.0" = streaming version; "s2.0w128" = streaming with a 128 ms window
        o, _, w = over[1:].partition("w")
        return refsub.suppress_streaming(y, ref, over=float(o), win_ms=int(w) if w else 40)
    if isinstance(over, tuple):   # (over, window seconds): dev probe of longer windows
        return refsub.suppress(y, ref, start=st, over=over[0], win_s=over[1])[0]
    return refsub.suppress(y, ref, start=st, over=over)[0]

def job(args):
    split, seed, overs, N = args[:4]
    msg = agent_audio(); path = args[4] if len(args) > 4 else None
    emsg = hard_path(msg, path) if path else msg   # what leaks back; the reference stays the clean agent audio
    beeps = [corpus.build_call(4 * k + 1, np.random.default_rng([seed, gi, k]), split, gap=g) for gi, g in enumerate(GAPS) for k in range(N)]
    nob = [corpus.build_call(4 * k + 2, np.random.default_rng([seed + 1, k]), split) for k in range(2 * N)]
    out = {}
    for name, e, bdb in CONDS:
        for over in [None] + list(overs):
            found = clip = 0
            for far, tr in beeps:
                y = quieter(far, tr, bdb)
                if e: y = echo(y, tr, emsg, *e)
                if over is not None: y = clean(y, tr, msg, over)
                ev = detect.detect(y, corpus.SR)
                found += any(abs(x["t"] - tr["beep"]["t0"]) <= 0.15 for x in ev if x["type"] == "beep_start")
                clip += policies.beep_restart(tr["phrases"], ev, fallback=1.5) + 0.3 < tr["beep"]["t1"]
            fr = 0
            if bdb == 0:
                for far, tr in nob:
                    y = far if not e else echo(far, tr, emsg, *e)
                    if over is not None: y = clean(y, tr, msg, over)
                    fr += policies.restarted(tr["phrases"], detect.detect(y, corpus.SR), fallback=1.5)
            out[f"{split}|{name}|{bdb}|{'raw' if over is None else (f"{over[0]}w{over[1]}" if isinstance(over, tuple) else over)}"] = {"found": found, "n": len(beeps), "clip": clip, "false_restarts": fr if bdb == 0 else None}
    return out

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "dev":
        jobs = [("dev", 737, (1.0, 2.0, 4.0), 10)]
    elif mode == "stream":   # dev only: streaming vs offline at the frozen over=2.0
        jobs = [("dev", 737, (2.0, "s2.0"), 10)]
    elif mode == "streamfresh":   # one look: frozen streaming v2 (over=2.0), held-out shapes, new seed 767
        jobs = [("heldout", 767, ("s2.0",), 10), ("heldout2", 767, ("s2.0",), 10)]
    elif mode == "hardstream":   # frozen streaming v2 and offline on the harder path, new seed 777
        jobs = [(sp, 777, (2.0, "s2.0"), 10, rt) for rt in (0.2, 0.5) for sp in ("heldout", "heldout2")]
    elif mode == "harddev":   # dev only, seed 737: does a longer window help on the harder path?
        jobs = [("dev", 737, (2.0, (2.0, 0.064), (2.0, 0.128)), 10, rt) for rt in (0.2, 0.5)]
    elif mode == "win128dev":   # dev only, seed 737: streaming 128 ms window vs 40 ms, harder path (rt 0.2/0.5) and easy path
        jobs = [("dev", 737, ("s2.0", "s2.0w128"), 10, rt) for rt in (0.2, 0.5)] + [("dev", 737, ("s2.0", "s2.0w128"), 10)]
    elif mode == "win128fresh":   # ONE look, new seed 787: frozen streaming 40 ms vs 128 ms on held-out shapes, both paths
        jobs = [(sp, 787, ("s2.0", "s2.0w128"), 10, rt) for rt in (0.2, 0.5) for sp in ("heldout", "heldout2")] + \
               [(sp, 787, ("s2.0", "s2.0w128"), 10) for sp in ("heldout", "heldout2")]
    elif mode == "hard":   # frozen over=2.0, new seed 757, room RT60 0.2 s and 0.5 s
        jobs = [("heldout", 757, (2.0,), 10, 0.2), ("heldout2", 757, (2.0,), 10, 0.2), ("heldout", 757, (2.0,), 10, 0.5), ("heldout2", 757, (2.0,), 10, 0.5)]
    else:
        ov = float(sys.argv[2]); jobs = [("heldout", 747, (ov,), 10), ("heldout2", 747, (ov,), 10)]
    with Pool(min(4, len(jobs))) as p:
        res = {}
        for j, r in zip(jobs, p.map(job, jobs)):
            res.update({(f"rt{j[4]}|" if len(j) > 4 else "") + k: v for k, v in r.items()})
    for k, v in res.items(): print(k, v)
    json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", f"refsub_{mode}.json"), "w"), indent=1)
