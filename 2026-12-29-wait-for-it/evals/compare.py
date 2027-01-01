"""The fixed comparison in plan.md: every policy tuned to mean decision delays of 0.5, 0.8 and 1.2 s on other callers,
scored on callers it never saw. usage: compare.py WORK_DIR [L] [--drop-late] [--words]"""
import sys, itertools, json; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.score import *
BUDGETS = (0.5, 0.8, 1.2); GRID = [.3, .4, .5, .6, .7, .85, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0, 2.5, 3.0, 4.0]
FINE = [round(.26 + .04 * i, 2) for i in range(94)]
KINDS = ['how can I help', 'anything else', 'other', 'which one', 'address', 'amount', 'name', 'phone number', 'day', 'time']

RULER = 'words' if '--words' in sys.argv else 'voice'
def table(T, pol, L):
    r = run(T, pol, L, RULER); return r['cut'].astype(float), r['delay'], (r['wasted'] > 0).astype(float)

class Family:
    """A set of settings, all played once on every turn; tuning is then only picking columns."""
    def __init__(self, name, keys, R, kinds=None):
        self.name = name; self.keys = keys
        self.cut = np.array([r[0] for r in R]); self.d = np.array([r[1] for r in R]); self.w = np.array([r[2] for r in R]); self.kinds = kinds
    def fit(self, tr, B):
        """Fewest cut-ins with mean delay <= B on the training turns. With kinds: one setting per kind, by a
        shared price per second of delay (the best split of the same total delay)."""
        if self.kinds is None:
            m = self.d[:, tr].mean(1); c = self.cut[:, tr].mean(1); ok = np.flatnonzero(m <= B + 1e-9)
            if not len(ok): return np.argmin(m)
            return ok[np.lexsort((m[ok], c[ok]))[0]]
        def at(lam):
            return {k: np.argmin([(self.cut[i, tr & (self.kinds == k)] + lam * self.d[i, tr & (self.kinds == k)]).sum() for i in range(len(self.keys))]) if (tr & (self.kinds == k)).any() else 0 for k in set(self.kinds)}
        def mean(ch): return np.mean(np.concatenate([self.d[ch[k], tr & (self.kinds == k)] for k in ch]))
        lo, hi = 1e-4, 10
        for _ in range(28):
            mid = (lo * hi) ** .5
            if mean(at(mid)) <= B: hi = mid
            else: lo = mid
        return at(hi)
    def pick(self, sel, te):
        if self.kinds is None: return self.cut[sel, te], self.d[sel, te], self.w[sel, te]
        ix = np.array([sel[k] for k in self.kinds[te]]); j = np.flatnonzero(te)
        return self.cut[ix, j], self.d[ix, j], self.w[ix, j]
    def label(self, sel): return self.keys[sel] if self.kinds is None else {k: self.keys[v] for k, v in sel.items()}

def folds(who, n=5, seed=7):
    u = np.random.default_rng(seed).permutation(np.unique(who)); return {k: i % n for i, k in enumerate(u)}

def cv(fam, who, B, n=5):
    f = folds(who, n); fo = np.array([f[k] for k in who]); c = np.zeros(len(who)); d = np.zeros(len(who)); w = np.zeros(len(who)); picks = []
    for i in range(n):
        te = fo == i; s = fam.fit(~te, B); picks.append(fam.label(s)); c[te], d[te], w[te] = fam.pick(s, te)
    return c, d, w, picks

def families(T, P, L):
    lk, st = Q.lk(P), Q.st(P); kinds = np.array([t['kind'] for t in T])
    rng = np.random.default_rng(3); shuf = rng.permutation(kinds)
    fx = {d: Q.fixed(d) for d in FINE}; fk = {d: Q.fixed(d) for d in GRID}; short = [x for x in GRID if x <= 1.2]
    def det(p, thrs, r=Q.ready): return {(t, a, b): Q.detector(p, t, a, b, r) for t in thrs for a in (short if len(thrs) > 1 else GRID) for b in GRID if b >= a}
    L1 = det(lk, [THR]); L3 = det(lk, [.1, .5, .7]); S = det(st, [.5], Q.smart_ready)
    spec = [('silence only', fx, None), ('what was asked + silence', fk, kinds), ('LiveKit detector', L1, None), ('LiveKit detector, threshold too', L3, None),
            ('LiveKit detector + what was asked', L1, kinds), ('LiveKit detector + shuffled question', L1, shuf), ('smart-turn', S, None), ('smart-turn + what was asked', S, kinds)]
    global _W; _W = (T, L, {id(d): d for _, d, _ in spec}); done = {}
    from multiprocessing import get_context
    jobs = [(i, k) for i, d in _W[2].items() for k in d]
    with get_context('fork').Pool(4) as p: cols = dict(zip(jobs, p.map(_col, jobs, 6)))
    return [Family(n, list(d), [cols[id(d), k] for k in d], ks) for n, d, ks in spec]
def _col(a): T, L, D = _W; return table(T, D[a[0]][a[1]], L)

if __name__ == '__main__':
    a = [x for x in sys.argv[2:] if x[0] != '-']; L = float(a[0]) if a else 0.7
    T, P = load(sys.argv[1]); who = np.array([t['who'] for t in T]); out = {}
    if '--drop-late' in sys.argv:
        T = [t for t in T if all(b['a'] - x['b'] <= 2 for x, b in zip(*(lambda w: (w, w[1:]))([s for s in t['segs'] if s['w']])))]; who = np.array([t['who'] for t in T])
    print(f'{len(T)} turns, {len(np.unique(who))} callers, reply sound {L} s after the decision')
    F = families(T, P, L)
    for B in BUDGETS:
        print(f'\nmean decision delay {B} s'); R = {}
        for f in F:
            c, d, w, picks = cv(f, who, B); R[f.name] = (c, d); ci = boot(who, lambda i: 100 * c[i].mean())
            print(f'{f.name:38s} cut-ins {100*c.mean():5.2f} [{ci[0]:.1f}, {ci[1]:.1f}]  delay {d.mean():.2f} p50 {np.median(d):.2f} p90 {np.percentile(d,90):.2f} over 1.5s {100*(d>1.5).mean():4.1f}%  dropped {100*w.mean():.1f}')
            out[f'{B}|{f.name}'] = dict(cut=100*c.mean(), ci=list(ci), delay=d.mean(), p50=float(np.median(d)), p90=float(np.percentile(d, 90)), slow=100*(d > 1.5).mean(), wasted=100*w.mean(), picks=str(picks[0]))
        base = R['LiveKit detector']
        for n in R:
            if n == 'LiveKit detector': continue
            diff = lambda i: 100 * (R[n][0][i].mean() - base[0][i].mean()); ci = boot(who, diff)
            print(f'   {n} minus LiveKit detector: {diff(np.arange(len(who))):+.2f} [{ci[0]:+.2f}, {ci[1]:+.2f}] cut-ins, {R[n][1].mean()-base[1].mean():+.3f} s'); out[f'{B}|{n}']['vs'] = [diff(np.arange(len(who))), *ci]
    json.dump(out, open(f'results/compare_{L}{"_early" if "--drop-late" in sys.argv else ""}{"_words" if RULER == "words" else ""}.json', 'w'), indent=1)
