"""Transcribe AN4 through each recogniser and line condition. usage: transcribe.py system cond [split]"""
import os, sys, json, zlib, numpy as np
from evals import an4, stt, phone
CONDS = {"studio": None, "phone": dict(noise_db=-45, loss=0.0), "phone2": dict(noise_db=-45, loss=0.0), "poor": dict(noise_db=-38, loss=0.02), "hd": dict(noise_db=-45), "hd2": dict(noise_db=-45)}
def degrade(x, cond, uid):
    if CONDS[cond] is None: return x
    rng = np.random.default_rng(zlib.crc32((uid + ("|2" if cond.endswith("2") else "")).encode()))
    x = x / (np.sqrt(np.mean(x**2)) + 1e-6) * 0.06
    if cond in ("hd", "hd2"): return phone.wideband(x, 16000, rng, **CONDS[cond])
    return phone.channel(x, 16000, rng, **CONDS[cond])
if __name__ == "__main__":
    system, cond = sys.argv[1:3]; split = sys.argv[3] if len(sys.argv) > 3 else "all"
    part = f"_{sys.argv[4]}" if len(sys.argv) > 4 else ""
    rec = stt.make(system)
    path = f"results/stt_{system}_{cond}_{split}{part}.jsonl"       # picks up where an earlier run stopped
    done = {json.loads(l)["id"] for l in open(path)} if os.path.exists(path) else set()
    with open(path, "a") as f:
        for u in an4.load():
            if u["id"] in done: continue
            if split != "all" and u["split"] != split: continue
            if not u["ref"] and u["words"] not in ("YES", "NO"): continue
            if len(sys.argv) > 4 and zlib.crc32(u["id"].encode()) % int(sys.argv[5]) != int(sys.argv[4]): continue
            x, sr = an4.audio(u["path"])
            r = stt.run(rec, degrade(x, cond, u["id"]))
            f.write(json.dumps(dict(id=u["id"], **r)) + "\n"); f.flush()
