"""Which answers to "is that letter there once or twice?" survive a phone line? Synthetic voices never used on held-out runs, letters often doubled
in names. A bare "Twice." came back as "Why?" or "Wife." half the time, so the agent now offers "single or double". usage: once_twice.py"""
import json, zlib, collections, numpy as np
from evals import stt as S
from evals.calls import say
from evals.replies import tts as piper
from evals.transcribe import degrade
from sayback.flow import Capture
if __name__ == "__main__":
    p, a, out = piper(), S.make("parakeet", 1), []
    F = dict(two=("Twice.", "Two.", "Double.", "Double {}.", "It's a double {}."), one=("Once.", "One.", "Single.", "Single {}.", "It's a single {}."))
    for want, forms in F.items():
        for form in forms:
            for v in [*range(10), *range(50, 60)]:                                # 50 and up only for held-out simulations
                c = "SLTEN"[v % 5]; x = np.pad(say(p, form.format(c), zlib.crc32(f"v{v}".encode()) % 904), 4800); t = S.run(a, degrade(x, "phone", f"{form}|{v}"))["text"]
                out.append(dict(want=want, form=form.format("S"), letter=c, voice=v, text=t, got=Capture._two(t, c)))
    json.dump(out, open("results/once_twice.json", "w"), indent=0)
    out = [r for r in out if r["voice"] < 50]
    for f in dict.fromkeys(r["form"] for r in out):
        L = [r for r in out if r["form"] == f]; print(f"{f:18} understood {sum(r['got'] == (r['want'] == 'two') for r in L)}, unclear {sum(r['got'] is None for r in L)}, wrong {sum(r['got'] == (r['want'] != 'two') for r in L)} of {len(L)}  ", dict(collections.Counter(r["text"] for r in L)))
