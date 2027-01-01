"""Were the caller's own lines thrown away? For each conversation of talk.py: lines in `dropped` that are mostly words the caller had said by then, and whether that thing got its answer in the end.
usage: ignored.py OUT.json ..."""
import json, re, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.talk import judge, ENOUGH
W = lambda t: set(re.findall(r"[\w']+", t.lower()))
def lines(r):
    ref = dict(zip(r['said'], r['ref'])); out = []
    for d in r['dropped']:
        w = W(d); k = max(ref, key=lambda k: len(w & W(ref[k])), default=None)
        if k is not None and len(w & W(ref[k])) >= max(2, .5 * len(w)): out.append((k, d, ref[k]))
    return out
def answered(r, k):
    a = [p for (p, _), n in zip(r['spoke'], r['said']) if n == k][0]; b = [p for (p, _), n in zip(r['spoke'], r['said']) if n > k]; return any(a + .3 < o[0] < (b[0] if b else 1e9) and o[2] >= ENOUGH * o[3] for o in r['on'])
if __name__ == '__main__':
    n = calls = never = own = 0
    for f in sys.argv[1:]:
        for i, r in json.load(open(f)).items():
            n += 1; L = lines(r); calls += bool(L); own += len(L); never += len({k for k, *_ in L if not answered(r, k)})
            for k, d, t in L: print(i, 'answered later' if answered(r, k) else 'NEVER ANSWERED', '| thrown away:', d, '| said:', t)
    print(f'{n} calls, {own} of the caller\'s own lines thrown away in {calls} calls, {never} things never answered')
