"""How well are the short answers understood? Synthetic voices (Piper) over the phone line, through each recogniser.
Cue answers ("S as in Sam"), bare letters, digits; plus AN4's real YES and NO. usage: replies.py system nvoices"""
import sys, os, json, zlib, collections, numpy as np, sherpa_onnx
from evals import stt, phone
from sayback.flow import WORDS, Capture
from sayback.doubt import RIVALS
M = os.environ.get("MODELS", "/tmp/models") + "/vits-piper-en_US-libritts_r-medium"
def tts():
    return sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(
        model=M + "/en_US-libritts_r-medium.onnx", tokens=M + "/tokens.txt", data_dir=M + "/espeak-ng-data"), num_threads=2)))
if __name__ == "__main__":
    system, nv = sys.argv[1], int(sys.argv[2]); T = tts(); rec = stt.make(system, 2); out = []
    from sayback.flow import DIGIT as D
    from sayback.spoken import NATO; N = {v: k for k, v in reversed(NATO.items())}
    chars = "".join(WORDS) + "".join(D)
    name = lambda c: f"{c} as in {WORDS[c]}" if c.isalpha() else D[c]
    forms = {"cue": lambda c: f"{name(c)}.", "bare": lambda c: f"{c if c.isalpha() else D[c]}.", "fix": lambda c: f"No, it's {name(c)}.",
             "nato": lambda c: f"{c} as in {N[c]}." if c.isalpha() else f"{D[c]}."}
    v0 = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    if len(sys.argv) > 4: forms = {k: forms[k] for k in sys.argv[4].split(",")}
    for v in range(v0, v0 + nv):
        sid = zlib.crc32(f"v{v}".encode()) % 904
        for form, f in forms.items():
            for c in chars:
                a = T.generate(f(c), sid=sid, speed=1.0); x = np.asarray(a.samples, np.float32); sec = len(x) / a.sample_rate
                x = x / (np.sqrt(np.mean(x**2)) + 1e-6) * 0.06
                z = np.zeros(a.sample_rate // 2, np.float32)
                y = phone.channel(np.concatenate([z, x, z]), a.sample_rate, np.random.default_rng(v * 1000 + ord(c)), noise_db=-45)
                r = stt.run(rec, y); k = Capture(); k.value = "?"
                old = "4" if c.isdigit() else "A" if c != "A" else "B"
                got = k._one(r["text"], old) if form != "fix" else (k._repair("Q" + (RIVALS.get(c) or "Q") + "Q", r["text"]) or "???")[1]
                out.append(dict(form=form, want=c, voice=v, text=r["text"], sec=round(sec, 2), got=got))
        json.dump(out, open(f"results/pool_{system}_{v0}.json", "w"))
    for form in forms:
        o = [r for r in out if r["form"] == form and (form != "fix" or r["want"] in RIVALS)]
        print(system, form, f"{sum(r['got'] == r['want'] for r in o)}/{len(o)}", [(r["want"], r["got"], r["text"]) for r in o if r["got"] != r["want"]][:25])
