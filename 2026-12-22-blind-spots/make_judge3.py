"""Third judge batch: the 20 later callers on the clean agent, and the bugs only they set off."""
import json, random
from blindspots.more_calls import CALLS
from blindspots.run import run_call
from make_judge import history, heard
SKIP = "impatient_talks_over"
if __name__ == "__main__":
    rnd, key, H, A = random.Random(303), {}, [], []
    bugs = {b["id"]: b for f in ("real", "invented", "organic") for b in json.load(open(f"bugs/{f}.json"))}
    def add(bug, call, r):
        for kind, f, L in (("history", history, H), ("heard", heard, A)):
            i = f"{rnd.randrange(16**5):05x}"; key[i] = {"bug": bug, "call": call, "kind": kind}
            lines = f(r).splitlines()
            if len(lines) > 60: lines = lines[:45] + [f"[... {len(lines) - 55} similar lines left out ...]"] + lines[-10:]
            L.append({"id": i, "text": "\n".join(lines)})
    for n in CALLS:
        if n != SKIP: add("clean", n, run_call(CALLS[n]))
    for b in json.load(open("data.json"))["bugs"]:
        if not b["reached"]:
            for c in b["more"][:2]: add(b["id"], c, run_call(CALLS[c], edits=bugs[b["id"]]["edits"]))
    for L, name in ((H, "history"), (A, "heard")):
        rnd.shuffle(L); json.dump(L, open(f"judge/items3_{name}.json", "w"), indent=1)
        with open(f"judge/b3_{name}.txt", "w") as fh:
            for it in L: fh.write(f"=== CALL {it['id']} ===\n{it['text']}\n\n")
    json.dump(key, open("judge/key3.json", "w"), indent=1); print(len(H))
