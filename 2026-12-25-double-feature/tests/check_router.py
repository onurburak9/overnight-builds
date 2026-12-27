"""AC2: router.py against the independent router on random queries, plus checks on every route's own legs.
Usage: python tests/check_router.py GTFS_FOLDER [queries per date]"""
import sys, random, datetime as dt, json, os
sys.path[:0] = [os.path.join(os.path.dirname(__file__), '..', 'src'), os.path.dirname(__file__)]
from router import *
from indep import Dij
f = Feed(sys.argv[1]); n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
L = f.links(); R = random.Random(7); same = bad = legbad = 0
for k in range(9):
    day = dt.date(2026, 12, 26) + dt.timedelta(k); C = f.day(day); ix = [c[0] for c in C]; D = Dij(C, L)
    real = {(c[4], c[2], c[0]) for c in C} ; end = {(c[4], c[3], c[1]) for c in C}
    for _ in range(n):
        s = R.randrange(9 * 3600, 26 * 3600); src = R.choice(list(CINEMAS)); acc = f.access(*CINEMAS[src][1:])
        A = scan(C, L, acc, s, s + 6000, ix); B = D.run(acc, s, s + 6000)
        for x in set(A) | set(B):
            if A.get(x, (None,))[0] == B.get(x): same += 1
            else:
                bad += 1
                if bad < 5: print('DIFF', day, src, s, x, A.get(x, (None,))[0], B.get(x))
        for x in R.sample(list(A), min(8, len(A))):
            t, at = s, None
            for a, dep, b, arr, trip in legs(A[x][1]):
                wait = acc[a] if at is None else dict(L[at])[a]
                if t + wait > dep or arr < dep or (trip, a, dep) not in real or (trip, b, arr) not in end: legbad += 1
                t, at = arr, b
print(f'{n * 9} queries, {same} station arrivals agree, {bad} differ, {legbad} bad legs')
sys.exit(bool(bad or legbad))
