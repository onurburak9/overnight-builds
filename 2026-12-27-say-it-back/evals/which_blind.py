"""A language model reading single answers blind, against the rules. make: writes the questions; score: reads results/which_answers.json."""
import json, sys, numpy as np
from evals.which_answers import pools
from sayback.flow import Capture, RIVALS, WORDS, DIGIT
cue = lambda c: DIGIT[c] if c.isdigit() else f"{c} as in {WORDS[c]}"
P = pools("parakeet"); rng = np.random.default_rng(3); Q = []
for name, n in (("own", 90), ("common", 40), ("ours", 20)):
    L = P[name]
    for i in rng.permutation(len(L))[:n]:
        w, t = L[i]; into = [o for o in RIVALS if RIVALS[o] == w]
        old = str(rng.choice(into)) if into and rng.random() < 0.5 else w
        if old in RIVALS: Q.append(dict(pool=name, want=w, held=old, other=RIVALS[old], text=t))
if __name__ == "__main__":
    if sys.argv[1] == "make":
        for i, q in enumerate(Q): print(f"{i}. Was it {cue(q['held'])}, or {cue(q['other'])}?  ->  {q['text']}")
    else:
        A = json.load(open("results/which_answers.json"))
        for name in ("own", "common", "ours"):
            I = [i for i, q in enumerate(Q) if q["pool"] == name]; m = r = none = 0; worse = 0; rw = 0
            for i in I:
                q = Q[i]; c = Capture(policy="doubt"); c.start(); c.value = q["held"]; c._at = (0, None); c._on_which(q["text"])
                a = A[i] if A[i] != "?" else q["held"]; none += A[i] == "?"
                m += a == q["want"]; r += c.value == q["want"]; worse += q["held"] == q["want"] != a; rw += q["held"] == q["want"] != c.value
            print(f"{name}: right after the answer: model {m}/{len(I)} ({none} left as unclear, {worse} good letters broken), rules {r}/{len(I)} ({rw} broken)")
