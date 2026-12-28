"""Random 6-letter codes, each clip used once: a language model reading the garbled words against fixed rules."""
import json, numpy as np
from evals.align import align
from sayback.flow import CUES; from sayback.spoken import cue_words
L = json.load(open("results/own_parakeet_30.json")) + json.load(open("results/own_parakeet_32.json"))
o = np.random.default_rng(11).permutation(len(L)); n = len(L) // 6
A = {a["n"]: a["code"] for a in json.load(open("results/model_codes_answers.json"))}; ok = r = ch = 0; bad = []
for k in range(n):
    I = [L[i] for i in o[k*6:k*6+6]]; t = "".join(x["letter"] for x in I); m = A[k]; ok += m == t; r += cue_words(" ".join(x["text"] for x in I), CUES, True) == t
    if len(m) == 6:
        for x, a in zip(I, m): ch += a == x["letter"]; bad += [] if a == x["letter"] else [(x["letter"], x["word"], x["text"], a)]
print(f"codes right: model {ok}/{n}, rules {r}/{n}; model letters right {ch}/{6*n}"); print(*bad, sep="\n")
