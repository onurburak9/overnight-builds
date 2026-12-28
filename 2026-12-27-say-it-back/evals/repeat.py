"""The 129 held-out names with sound, run twice: once at 3:40 AM, once at 5:40 AM on the finished code with both ways under the same load. The same
recordings and the same assumed caller (notices 80% of clear mistakes), so a repeat shows run-to-run noise, not how other people would do.
usage: python -m evals.repeat"""
import json, numpy as np
from evals.first_hearing import boot
bad = lambda r: int(r["status"] not in ("unresolved", "stuck") and not r["right"])
def get(name, policy): return {r["id"]: r for r in json.load(open(f"results/calls_held_{name}.json")) if r["kind"] == "letters" and r["policy"] == policy}
def gap(label, A, B):
    ids = sorted(A[0]); n = len(ids); mean = lambda runs, i, f: np.mean([f(r[i]) for r in runs]); sec = lambda r: r["sec"]; spk = lambda i: A[0][i]["spk"]
    d = [(spk(i), mean(B, i, bad) - mean(A, i, bad)) for i in ids]; lo, hi = 100 * boot(d); t = [(spk(i), mean(B, i, sec) - mean(A, i, sec)) for i in ids]; tlo, thi = boot(t)
    w = lambda R: " and ".join(str(sum(map(bad, r.values()))) for r in R)
    print(f"{label:11}{n} names: read-back {w(A)} saved wrong, two recognisers {w(B)}; {100*np.mean([x for _, x in d]):+.1f} per 100 [{lo:+.1f} to {hi:+.1f}], {np.mean([x for _, x in t]):+.1f} s [{tlo:+.1f} to {thi:+.1f}]")
if __name__ == "__main__":
    A = [get("missed_readback", "readback"), get("twelfth", "readback")]; B = [get("missed_second", "second+ask"), get("twelfth", "second+ask")]
    gap("first run", A[:1], B[:1]); gap("second run", A[1:], B[1:]); gap("both", A, B)
