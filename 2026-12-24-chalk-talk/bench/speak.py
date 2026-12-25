"""Speak each sentence with Piper, hear it with Whisper base.en. python3 bench/speak.py heldout -> bench/llm/heard_heldout.json
Models: k2-fsa/sherpa-onnx release assets in /tmp/models. Two processes, about a minute."""
import json, random, re, sys, os
from multiprocessing import Pool
M = "/tmp/models/"
def norm(t):
    n = {"1": "one", "2": "two", "3": "three", "4": "four", "5": "five"}
    return [n.get(w, w) for w in re.sub(r"[^a-z0-9' ]+", " ", t.lower().replace("’", "'")).split()]
def work(a):
    part, items = a; import sherpa_onnx as so, numpy as np
    P = M + "vits-piper-en_US-libritts_r-medium/"; W = M + "sherpa-onnx-whisper-base.en/base.en-"
    tts = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(model=P + "en_US-libritts_r-medium.onnx", tokens=P + "tokens.txt", data_dir=P + "espeak-ng-data"), num_threads=2)))
    asr = so.OfflineRecognizer.from_whisper(encoder=W + "encoder.int8.onnx", decoder=W + "decoder.int8.onnx", tokens=W + "tokens.txt", num_threads=2)
    out = []
    for d in items:
        r = random.Random(d["id"]); g = tts.generate(" ".join(d["words"]), sid=r.randrange(900), speed=r.uniform(0.95, 1.2))
        x = np.array(g.samples, dtype=np.float32); x = np.interp(np.arange(0, len(x), g.sample_rate / 16000), np.arange(len(x)), x).astype(np.float32); x = np.concatenate([np.zeros(4800, np.float32), x, np.zeros(8000, np.float32)])
        s = asr.create_stream(); s.accept_waveform(16000, x); asr.decode_stream(s); out.append({"id": d["id"], "said": " ".join(d["words"]), "heard": " ".join(norm(s.result.text))})
    return out
if __name__ == "__main__":
    f = sys.argv[1]; D = [json.loads(l) for l in open(f"bench/{f}.jsonl")]
    with Pool(2) as p: R = sum(p.map(work, [(i, D[i::2]) for i in range(2)]), [])
    R.sort(key=lambda x: x["id"]); json.dump(R, open(f"bench/llm/heard_{f}.json", "w"), indent=0)
    def wer(a, b):
        a, b = a.split(), b.split(); L = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            p, L[0] = L[0], i
            for j, y in enumerate(b, 1): p, L[j] = L[j], min(L[j] + 1, L[j - 1] + 1, p + (x != y))
        return L[-1], len(a)
    e = [wer(x["said"], x["heard"]) for x in R]; print(f, "word errors", round(100 * sum(a for a, _ in e) / sum(b for _, b in e), 1), "%  sentences heard exactly", sum(a == 0 for a, _ in e), "/", len(R))
