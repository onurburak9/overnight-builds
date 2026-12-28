"""What if the read-back says "V as in Virginia" for the letters that rhyme with B, and plain letters for the rest?
ASSUMED: a wrong letter with a word on it is noticed like any clear mistake; without the word, 60% as often (Caller.alike). Measured: the seconds.
So this shows how much the idea could give at most and what it costs, not that callers do notice more.
usage: words_back.py dev|held"""
import sys, numpy as np
from multiprocessing import Pool
from evals.simulate import World, Caller, table
from evals.first_hearing import boot
from sayback.flow import RHYMES, BLURRED
SETS = {"plain": "", "rhymes": RHYMES, "rhymes+FSMN": BLURRED, "every letter": "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
def one(a):
    k, p, s = a; return a, table(W, (k,), (p,), Caller(), 20, use_list=True, know_length=True, read_words=SETS[s])[p]
if __name__ == "__main__":
    which = sys.argv[1]; W = World("parakeet", "phone", which, second="whisper")
    with Pool(4) as p: R = dict(p.map(one, [(k, q, s) for k in ("letters", "mixed") for q in ("readback", "second+ask") for s in SETS], chunksize=1))
    for (k, q, s), L in R.items():
        B = R[k, q, "plain"]; g = [(x[0], x[1] - y[1]) for x, y in zip(L, B)]; lo, hi = 100 * boot(g)
        print(f"{which} {k:8}{q:11}{s:13} wrong {100*np.mean([r[1] for r in L]):5.1f}, given up {100*np.mean([r[2] for r in L]):4.1f}, +{np.mean([r[3] for r in L]):4.1f} s   against plain {100*np.mean([x for _, x in g]):+.1f} [{lo:+.1f} to {hi:+.1f}]")
