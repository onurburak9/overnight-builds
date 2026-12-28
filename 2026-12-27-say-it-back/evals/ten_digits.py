"""Ten-digit numbers: is it safe to skip the read-back when two recognisers agree? AN4 holds few full phone numbers, so each one here is two
or three number recordings by the SAME real person, joined with 0.35 s between them, then sent down the line. No rule was fitted on these.
usage: ten_digits.py make parakeet|whisper phone|poor|hd ; ten_digits.py report"""
import sys, json, zlib, itertools, collections, numpy as np
from evals import an4, stt
from evals.transcribe import degrade
from evals.my_calls import heard, interval
LINES = ("hd", "phone", "poor")
def numbers(per=6):
    by = collections.defaultdict(list)
    for u in an4.load():
        if u["kind"] == "digits" and u["ref"].isdigit() and not u["cmd"]: by[u["spk"]].append(u)
    for spk, U in sorted(by.items()):
        C = [c for n in (1, 2, 3) for c in itertools.permutations(U, n) if sum(len(u["ref"]) for u in c) == 10 and len({u["id"] for u in c}) == n]
        rng = np.random.default_rng(zlib.crc32(spk.encode())); rng.shuffle(C); seen = set(); got = 0
        for c in C:
            key = frozenset(u["id"] for u in c)
            if key in seen: continue
            seen.add(key); got += 1; yield dict(id=f"{spk}-{got}", spk=spk, held=an4.held_out(c[0]), ref="".join(u["ref"] for u in c), parts=[u["path"] for u in c])
            if got == per: break
def sound(n):
    out = []
    for p in n["parts"]:
        x = an4.audio(p)[0]; i = np.flatnonzero(np.abs(x) > 0.03 * np.abs(x).max()); x = x[max(0, i[0] - 1600):i[-1] + 1600]
        out += [x / (np.sqrt(np.mean(x**2)) + 1e-6) * 0.06, np.random.default_rng(1).standard_normal(5600).astype(np.float32) * 2e-4]
    return np.concatenate(out[:-1]).astype(np.float32)
def shape(c): return "wrong length" if len(c) != 10 else ""
if __name__ == "__main__":
    if sys.argv[1] == "make":
        rec = stt.make(sys.argv[2]); out = {n["id"]: stt.run(rec, degrade(sound(n), sys.argv[3], n["id"]))["text"] for n in numbers()}
        json.dump(out, open(f"results/ten_{sys.argv[2]}_{sys.argv[3]}.json", "w"), indent=0); sys.exit()
    N = list(numbers()); print(len(N), "numbers from", len({n["spk"] for n in N}), "people,", sum(n["held"] for n in N), "from held-out speakers")
    for line in LINES:
        A, B = (json.load(open(f"results/ten_{s}_{line}.json")) for s in ("parakeet", "whisper"))
        for who, S in (("everyone", N), ("held-out", [n for n in N if n["held"]])):
            R = [(n, heard(A[n["id"]], "digits"), heard(B[n["id"]], "digits")) for n in S]
            agree = [(n, a) for n, a, b in R if a == b and len(a) == 10]; bad = [(n["ref"], a) for n, a in agree if a != n["ref"]]
            short = [(n, a) for n, a, b in R if a == b and len(a) != 10]; ok = len(agree) - len(bad)
            print(f"{line:6}{who:9} right: Parakeet {sum(a == n['ref'] for n, a, _ in R)}/{len(R)}, Whisper {sum(b == n['ref'] for n, _, b in R)}/{len(R)}. "
                  f"Agree on ten digits: {len(agree)} ({100*len(agree)/len(R):.0f}%), right {ok}, wrong {len(bad)} {bad}; at least {interval(ok, len(agree))[0]:.1f} in 100. Agree on another length: {len(short)}")
