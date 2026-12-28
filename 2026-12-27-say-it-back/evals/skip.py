"""When is it safe to skip the read-back? Gates on the first hearing, chosen on development speakers.
agree: a second recogniser (free, runs on the same audio) wrote the same value. sure: the doubt score's chance that every character is right.
usage: skip.py dev|held [first] [second] [cond]"""
import sys, json, numpy as np, zlib
from evals import an4
from evals.first_hearing import boot
from sayback.doubt import heard, score, weights, p_all_right
from sayback.spoken import parse
def value(r, kind):
    v = parse(r["text"], kind != "digits")
    return "".join("0" if c == "O" else c for c in v if c.isdigit() or c == "O") if kind == "digits" else v
def rows(which, a="parakeet", b="whisper", cond="phone"):
    R = {s: {r["id"]: r for r in map(json.loads, open(f"results/stt_{s}_{cond}_all.jsonl"))} for s in (a, b)}
    for u in an4.load():
        if not u["ref"] or u["cmd"] or len(u["ref"]) < 3 or an4.held_out(u) != (which == "held") or u["id"] not in R[a] or u["id"] not in R[b]: continue
        r = R[a][u["id"]]; hs = score(heard(r["text"], r["tokens"], r["ts"], r["lp"], u["kind"] != "digits"), weights().get(a))
        v, w = value(r, u["kind"]), value(R[b][u["id"]], u["kind"])
        yield dict(id=u["id"], spk=u["spk"], kind=u["kind"], ref=u["ref"], v=v, w=w, right=v == u["ref"], right2=w == u["ref"], agree=v == w, p=p_all_right(hs) if hs else 0.0)
if __name__ == "__main__":
    which = sys.argv[1]; a, b, cond = (sys.argv[2:] + ["parakeet", "whisper", "phone"][len(sys.argv) - 2:])[:3]
    L = list(rows(which, a, b, cond))
    for kind in ("letters", "mixed", "digits"):
        K = [x for x in L if x["kind"] == kind]; n = len(K); print(f"\n{which} {cond} {a}+{b} {kind}: {n} values, first right {np.mean([x['right'] for x in K]):.0%}, second right {np.mean([x['right2'] for x in K]):.0%}")
        G = {"agree": lambda x: x["agree"]}
        for t in (.5, .6, .7, .8, .85, .9): G[f"sure>{t}"] = lambda x, t=t: x["p"] > t; 
        for t in (.5, .7): G[f"agree & sure>{t}"] = lambda x, t=t: x["agree"] and x["p"] > t
        for g, f in G.items():
            S = [x for x in K if f(x)]
            if S: print(f"  {g:16} skips {len(S)/n:4.0%}, of those wrong {sum(not x['right'] for x in S)} of {len(S)} = {np.mean([not x['right'] for x in S]):.0%};  the wrong ones left to a read-back: {sum(not x['right'] for x in K) - sum(not x['right'] for x in S)} of {sum(not x['right'] for x in K)}")
