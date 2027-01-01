"""Settings a person can type in, on every turn: LiveKit's defaults, higher thresholds, a longer wait after an address or a phone number, and
what waitfor/patience.py does. Speech-to-text is taken to need 0.5 s, for every row. The delays were picked on these same calls, so no row is a held-out
result; the spread over five groups of callers is printed instead. usage: simple.py WORK_DIR [SOUND] [LAG]"""
import sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.score import *
from waitfor import enough as E
from waitfor.questions import asked
KINDS = ('address', 'phone number')
def heard(t, j): b = t['segs'][j]['b'] + .15; return ' '.join(w for w, e in t['heard'] if e <= b)
def which(t): return 'zip code' if 'zip' in t['ask'] and 'address' not in t['ask'] else t['kind']
def state(t, j): return E.state(which(t), heard(t, j))
def late(t): sp = [s for s in t['segs'] if s['w']]; return any(b['a'] - a['b'] > 2 for a, b in zip(sp, sp[1:]))
if __name__ == '__main__':
    T, P = load(sys.argv[1]); lk = Q.lk(P); who = np.array([t['who'] for t in T]); a = [float(x) for x in sys.argv[2:]]; L = a[0] if a else .7; G = a[1] if len(a) > 1 else .5
    mine = {k: np.array([t['kind'] == k for t in T]) for k in KINDS}; mine['both'] = mine['address'] | mine['phone number']; short = ~np.array([late(t) for t in T])
    u = np.random.default_rng(7).permutation(np.unique(who)); grp = np.array([{k: i % 5 for i, k in enumerate(u)}[w] for w in who])
    print(f'first sound {L} s after the decision, words {G} s after the last one; {len(T)} turns, {mine["both"].sum()} of them after an address or phone question; {(~short).sum()} with a pause over 2 s inside')
    print('question read from the agent\'s line (waitfor/questions.py) as in this dataset: ' + ', '.join(f"{k} {100*np.mean([asked(t['ask']) in (k, 'zip code') for t in T if t['kind'] == k]):.0f}%" for k in KINDS) + f"; read into another line {sum(asked(t['ask']) in E.DONE for t in T if t['kind'] not in KINDS)} of {(~mine['both']).sum()}")
    d = lambda thr, lo, hi: Q.after_words(Q.detector(lk, thr, lo, hi), G); W = lambda h: {k: h for k in KINDS}; D = Q.detector(lk, THR, .3, 2.5)
    R = {'LiveKit defaults': d(THR, .3, 2.5), 'min_delay 0.7': d(THR, .7, 2.5), 'min_delay 1.0': d(THR, 1.0, 2.5), 'threshold 0.5': d(.5, .3, 2.5), 'threshold 0.7': d(.7, .3, 2.5)}
    R['4 s after those questions, always'] = Q.hold(D, W(4.0), None, G)
    Y = Q.surely(lk, THR)
    for h in (2.5, 4.0): R[f'patience.py with {h} s'] = Q.hold(D, W(h), state, G)
    for h in ((2.0, 4.0), (2.5, 4.0), (3.0, 4.0), (4.0, 6.0)): R['patience.py with %s / %s s' % h + (' (default)' if h == (2.5, 4.0) else '')] = Q.hold(D, W(h), state, G, Y)
    R['patience.py + threshold 0.5'] = Q.hold(Q.detector(lk, .5, .3, 2.5), W((2.5, 4.0)), state, G, Q.surely(lk, .5)); base = None; out = {}
    for n, p in R.items():
        r = run(T, p, L); base = base or r; c, w = r['cut'], r['delay']; f = lambda i: 100 * (c[i].mean() - base['cut'][i].mean()); m = mine['both']; g = [100 * c[grp == k].mean() for k in range(5)]
        ci = boot(who, f, 400) if r is not base else [0, 0]
        print(f"{n:40s} jumped in {100*c.mean():4.1f} per 100 (groups {min(g):.1f} to {max(g):.1f}; without pauses over 2 s {100*c[short].mean():.1f})  wait {w.mean():.2f} s, p90 {np.percentile(w, 90):.2f}, over 1.5 s {100*(w > 1.5).mean():.0f}%  minus defaults {f(np.arange(len(T))):+.1f} [{ci[0]:+.1f}, {ci[1]:+.1f}]")
        print('      ' + '; '.join(f"{k} {100*c[mine[k]].mean():.0f}%" for k in KINDS) + f"; those answers wait {w[m].mean():.2f} s, half under {np.median(w[m]):.2f}, over 2.4 s {100*(w[m] > 2.4).mean():.0f}%")
