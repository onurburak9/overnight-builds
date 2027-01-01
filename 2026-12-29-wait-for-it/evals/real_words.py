"""Does the drop-in still work on what real recognisers write? Same turns, same replay as simple.py, only the words differ.
usage: real_words.py WORK_DIR STT_DIR [--misses NAME]      STT_DIR holds NAME.json from real_stt.py"""
import glob, os, re, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.score import *
from evals.simple import which
from waitfor import enough as E
from waitfor.patience import HOLD
LAG, SOUND, KINDS = .5, .7, ('address', 'phone number')
def typed(t):
    """What the person who wrote the transcript heard, handed over 0.5 s after each stretch of speech."""
    out = []; w = []
    for s in t['segs']: w = w + s['w']; out.append((s['b'] + LAG, ' '.join(w)))
    return out
def machine(t): w = [x for x, _ in t['heard']]; return [(e + LAG - .15, ' '.join(w[:i + 1])) for i, (_, e) in enumerate(t['heard'])]
def stt(name, O):
    def f(t):
        v = O[t['id']]
        if name == 'parakeet-grow': return [(a + LAG - .25, x) for a, x in v]
        return [(a + LAG - .25, ' '.join(x for _, x in v[:i + 1])) for i, (a, _) in enumerate(v)] if name == 'parakeet' else v
    return f
def at(ev, x): return next((s for a, s in reversed(ev) if a <= x + 1e-6), '')
def drop_in(base, sure, words):
    """The wait can end late too: a last digit that arrives after 0.9 s ends it at 0.9 s."""
    memo = {}
    def f(t, j, s, g):
        d = max(LAG, base(t, j, s, g))
        if t['kind'] not in HOLD: return d
        ev = memo.setdefault(t['id'], words(t)); b = t['segs'][j]['b']; k = which(t); st = E.state(k, at(ev, b + LAG))
        if st != 'hold': return d
        w = HOLD[k][0] if sure(t, j, s, g) else HOLD[k][1]; done = next((a - b for a, x in ev if b + LAG < a < b + w and E.state(k, x) == 'complete'), w); return max(d, done)
    return f
if __name__ == '__main__':
    T, P = load(sys.argv[1]); T = [t for t in T if t['kind'] in KINDS]; S = {'typed by a person': typed, "the dataset's recogniser": machine}
    for f in sorted(glob.glob(sys.argv[2] + '/*.json')): n = os.path.basename(f)[:-5]; S[n] = stt(n, json.load(open(f)))
    if '--misses' in sys.argv:
        n = sys.argv[sys.argv.index('--misses') + 1]
        for t in T:
            h, x = typed(t)[-1][1], (S[n](t) or [(0, '')])[-1][1]
            if E.state(which(t), h) == 'complete' and E.state(which(t), x) != 'complete': print(f"{which(t):12s} {x}\n{'':12s} {h}")
        sys.exit()
    lk = Q.lk(P); base = Q.detector(lk, THR, .3, 2.5); sure = Q.surely(lk, THR); who = np.array([t['who'] for t in T]); adr = np.array([t['kind'] == 'address' for t in T]); D = run(T, Q.after_words(base, LAG), SOUND)
    p = lambda n, r, x='': print(f"{n:26s} jumped in: addresses {100*r['cut'][adr].mean():3.0f}%, phone numbers {100*r['cut'][~adr].mean():3.0f}%   wait {r['delay'].mean():.2f} s, half under {np.median(r['delay']):.2f}, {100*(r['delay'] > 2.4).mean():.0f}% over 2.4 s   {x}")
    print(f'{len(T)} answers, {adr.sum()} of them to an address question; first sound {SOUND} s after the decision'); p('LiveKit defaults', D)
    whole = [E.state(which(t), typed(t)[-1][1]) == 'complete' for t in T]
    for n, f in S.items():
        r = run(T, drop_in(base, sure, f), SOUND); end = [E.state(which(t), (f(t) or [(0, '')])[-1][1]) for t in T]; ci = boot(who, lambda i: 100 * (r['cut'][i].mean() - D['cut'][i].mean()), 400)
        got = [e == 'complete' for e, h in zip(end, whole) if h]; p(n, r, f"minus defaults {100*(r['cut'].mean()-D['cut'].mean()):+.0f} [{ci[0]:+.0f}, {ci[1]:+.0f}] per 100; whole number seen in {100*np.mean(got):.0f}% of the {sum(whole)} that were given whole")
