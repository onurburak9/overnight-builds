"""Fifth judge batch: version 1 and version 2 of the agent on the third set of callers, mixed and unlabelled."""
import json, random
from blindspots.third_calls import CALLS
from blindspots.run import run_call
from make_judge import history
if __name__ == "__main__":
    rnd, key, L = random.Random(505), {}, []
    for n in CALLS:
        for v in (1, 2):
            i = f"{rnd.randrange(16**5):05x}"; key[i] = {"call": n, "version": v}
            L.append({"id": i, "text": history(run_call(CALLS[n], version=v))})
    rnd.shuffle(L); json.dump(L, open("judge/items5.json", "w"), indent=1); json.dump(key, open("judge/key5.json", "w"), indent=1)
    open("judge/b5.txt", "w").write("".join(f"=== CALL {it['id']} ===\n{it['text']}\n\n" for it in L)); print(len(L))
