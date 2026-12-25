"""Does LiveKit's bundled turn detector (turn-detector-v1-mini) know that someone who stopped to point isn't finished?
Speaks each held-out sentence up to the word before a touched "he/here/there", and the whole sentence, then asks the detector.
python bench/turn/speak.py -> bench/turn/eot.json   (needs /tmp/models, sherpa-onnx; about a minute on 4 cores)"""
import json, random
from multiprocessing import Pool
P = "/tmp/models/vits-piper-en_US-libritts_r-medium/"

def work(a):
    import numpy as np, sherpa_onnx as so
    from livekit.local_inference import EOT
    tts = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(
        model=P + "en_US-libritts_r-medium.onnx", tokens=P + "tokens.txt", data_dir=P + "espeak-ng-data"), num_threads=1)))
    eot, out = EOT(), []
    for d, voice in a:
        r = random.Random(f"{d['id']}/{voice}"); sid, speed = r.randrange(900), r.uniform(0.95, 1.2)
        cuts = sorted({f["w"] for f in d["refs"] if f["tap"] and f["w"] > 0})
        for w in [*cuts, len(d["words"])]:
            for how, mark in ([("comma", ","), ("flat", ""), ("dots", "...")] if w < len(d["words"]) else [("full", "")]):
                g = tts.generate(" ".join(d["words"][:w]) + mark, sid=sid, speed=speed)
                x = np.array(g.samples, np.float32); x = np.interp(np.arange(0, len(x), g.sample_rate / 16000), np.arange(len(x)), x)
                loud = np.flatnonzero(np.abs(x) > 0.02 * np.abs(x).max()); x = x[loud[0]:loud[-1] + 1]  # drop Piper's own silence
                noise = np.random.default_rng(1).normal(0, 12, len(x) + 8000 + 4800)                    # a quiet room, not digital zero
                pcm = noise; pcm[8000:8000 + len(x)] += x / max(1e-6, np.abs(x).max()) * 12000            # 0.5 s before, 0.3 s after, as LiveKit has it
                pcm = pcm.astype(np.int16)
                out.append({"id": d["id"], "voice": voice, "w": w, "how": how, "p": round(eot.predict(pcm[-32000:].copy(), len(pcm)), 4), "secs": round(len(x) / 16000, 2)})
    return out

if __name__ == "__main__":
    from livekit.local_inference import EOT_THRESHOLDS
    D = [json.loads(l) for l in open("bench/heldout.jsonl")]
    jobs = [(d, v) for d in D for v in range(2)]
    with Pool(4) as p: R = sum(p.map(work, [jobs[i::4] for i in range(4)]), [])
    th = EOT_THRESHOLDS["en"]; json.dump({"threshold": th, "rows": R}, open("bench/turn/eot.json", "w"))
    print("threshold", th)
    for how in ["full", "comma", "dots", "flat"]:
        s = [x["p"] >= th for x in R if x["how"] == how]; print(f"{how:6} says finished {sum(s)}/{len(s)} = {100 * sum(s) / len(s):.0f}%")
