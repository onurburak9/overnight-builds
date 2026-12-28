"""Does the answer to "Was it S as in Seattle, or F as in Florida?" lead to the right letter? Three situations per recorded (synthetic) answer:
keep = the letter held was right; swap = the other offered letter is right; third = neither offered letter is right (should leave or fix, never worsen)."""
import json, glob, collections, sys
from sayback.flow import Capture, RIVALS
from sayback.doubt import GROUPS
def pools(system):
    P = {"ours": [(p["want"], p["text"]) for f in glob.glob(f"results/pool_{system}_*.json") for p in json.load(open(f)) if p["form"] == "cue" and p["want"].isalpha()],
         "common": [(p["letter"], p["text"]) for f in glob.glob(f"results/alphabet_{system}_*.json") for p in json.load(open(f))],
         "own": [(p["letter"], p["text"]) for f in glob.glob(f"results/own_{system}_*.json") for p in json.load(open(f))]}
    return {k: v for k, v in P.items() if v}
def judge(want, old, text):
    c = Capture(policy="doubt"); c.start(); c.value = old; c._at = (0, None); c._queue = []; s = c._on_which(text)
    return "right" if c.value == want else "kept" if c.value == old else "worse"
if __name__ == "__main__":
    for name, L in pools(sys.argv[1]).items():
        C = collections.Counter(); bad = []
        for w, t in L:
            olds = [("keep", w)] + [("swap", o) for o in RIVALS if RIVALS[o] == w] + [("third", o) for g in GROUPS.values() if w in g for o in g if o != w and o.isalpha() and RIVALS.get(o) != w]
            for k, o in olds:
                j = judge(w, o, t); C[k, j] += 1
                if j != "right" and k != "third": bad.append((k, w, "held " + o, t))
        print(sys.argv[1], name, {k: dict((j, C[k, j]) for j in ("right", "kept", "worse")) for k in ("keep", "swap", "third")})
        if "-v" in sys.argv: print(*bad[:40], sep="\n")
