"""Could the held wait be shorter when LiveKit's detector is sure? (sure, unsure) pairs for the "some of the number" state. This is where patience.py's 2.5 / 4 comes from. usage: two_holds.py WORK_DIR"""
import sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.simple import *
T, P = load(sys.argv[1]); lk = Q.lk(P); T = [t for t in T if t['kind'] in KINDS]; who = np.array([t['who'] for t in T]); D = Q.detector(lk, THR, .3, 2.5); S = {(t['id'], j): state(t, j) for t in T for j in range(len(t['segs']))}
def pol(a, b):
    h = Q.detector(lk, THR, a, b)
    return lambda t, j, s, g: max(.5, {'normal': D, 'hold': h, 'complete': D}[S[t['id'], j]](t, j, s, g))
print(f'{len(T)} answers to address and phone questions'); R = {}
for a in (1.0, 1.5, 2.0, 2.5, 3.0, 4.0):
    for b in (2.5, 3.0, 4.0, 6.0):
        if b >= a: r = run(T, pol(a, b)); R[a, b] = (100 * r['cut'].mean(), r['delay'].mean(), np.percentile(r['delay'], 90))
for k, (c, d, p) in sorted(R.items(), key=lambda x: x[1][1]): print(f"sure {k[0]} / unsure {k[1]}: jumped in {c:4.1f} per 100, wait {d:.2f} s, p90 {p:.1f}{'   *' if not any(q[0] < c and q[1] <= d + 1e-9 for q in R.values()) else ''}")
