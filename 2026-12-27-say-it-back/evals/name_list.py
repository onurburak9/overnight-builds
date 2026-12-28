"""Does a list of 88,799 US surnames plus first names repair spelled names for free, and what does it break?
usage: name_list.py system cond dev|held"""
import sys, json, collections, names
from evals.first_hearing import rows
from sayback.doubt import RIVALS, GROUPS
from sayback.spoken import parse
def load():
    F = {}
    for f in ("all.last", "male.first", "female.first"):
        for l in open(f"{names.__path__[0]}/dist.{f}"):
            w, p = l.split()[:2]; F[w] = F.get(w, 0) + float(p) + 0.0005
    return F
def near(v, F):
    """Known names one phone-line mistake away: a swap for a letter that sounds alike, or a doubled letter lost."""
    C = {}
    for i, c in enumerate(v):
        for g in GROUPS.values():
            if c in g:
                for r in g:
                    w = v[:i] + r + v[i + 1:]
                    if r != c and r.isalpha() and w in F: C[w] = F[w] * (4 if RIVALS.get(r) == c or RIVALS.get(c) == r else 1)
        w = v[:i] + c + v[i:]
        if w in F: C[w] = F[w]
    return sorted(C.items(), key=lambda x: -x[1])
if __name__ == "__main__":
    system, cond, which = sys.argv[1:4]; F = load(); n = collections.Counter(); ex = collections.defaultdict(list)
    for s, c, u, r in rows(which):
        if (s, c) != (system, cond) or u["kind"] != "letters" or len(u["ref"]) < 3 : continue
        h = parse(r["text"]); inlist = u["ref"] in F; k = "listed" if inlist else "not listed"; n[k] += 1; n[k, "right before"] += h == u["ref"]
        fix = h if h in F or not near(h, F) else near(h, F)[0][0]
        n[k, "right after"] += fix == u["ref"]
        if fix != h: ex["fixed" if fix == u["ref"] else "BROKE" if h == u["ref"] else "still wrong"].append((u["ref"], h, fix))
        if h in F and h != u["ref"]: ex["wrong but a real name"].append((u["ref"], h))
    print(system, cond, which, dict(n))
    for k, v in ex.items(): print(" ", k, len(v), v[:25] if which == "dev" else "")
