"""Second judge batch: up to two more changed calls per bug (one a rule caught, if any), plus fresh clean calls."""
import json, random
from blindspots.calls import CALLS
from blindspots.run import run_call
from make_judge import history, heard
if __name__ == "__main__":
    rnd, key, H, A = random.Random(77), {}, [], []
    done = {(k["bug"], k["call"]) for k in json.load(open("judge/key.json")).values()}
    bugs = {b["id"]: b for f in ("real", "invented", "organic") for b in json.load(open(f"bugs/{f}.json"))}
    def add(bug, call, r):
        for kind, f, L in (("history", history, H), ("heard", heard, A)):
            i = f"{rnd.randrange(16**5):05x}"; key[i] = {"bug": bug, "call": call, "kind": kind}
            lines = f(r).splitlines()
            if len(lines) > 60: lines = lines[:45] + [f"[... {len(lines) - 55} similar lines left out ...]"] + lines[-10:]
            L.append({"id": i, "text": "\n".join(lines)})
    for n in CALLS: add("clean", n, run_call(CALLS[n], seed=901))
    for o in json.load(open("sweep1.json")):
        left = [c for c in o["changed"] if (o["id"], c) not in done]
        caught = [c for c in left if any(c in f for f in o["found"].values())]
        rnd.shuffle(left)
        pick = list(dict.fromkeys(caught[:1] + left))[:2]
        for c in pick: add(o["id"], c, run_call(CALLS[c], edits=bugs[o["id"]]["edits"]))
    for L, name in ((H, "history"), (A, "heard")):
        rnd.shuffle(L); half = (len(L) + 1) // 2
        for k in (0, 1):
            with open(f"judge/b2_{name}_{k}.txt", "w") as fh:
                for it in L[k * half:(k + 1) * half]: fh.write(f"=== CALL {it['id']} ===\n{it['text']}\n\n")
        json.dump(L, open(f"judge/items2_{name}.json", "w"), indent=1)
    json.dump(key, open("judge/key2.json", "w"), indent=1); print(len(H))
