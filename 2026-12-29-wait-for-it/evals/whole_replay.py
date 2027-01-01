"""waitfor/whole.py on every address and phone answer, replayed with what Parakeet wrote for the whole answer at each pause. Which hold, and how long to
keep words without a digit back ("yes, it's ..."), since LiveKit's own wait applies again once it has been given any text. Also what it costs in audio sent.
usage: whole_replay.py WORK_DIR STT_DIR"""
import sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.real_words import *
from waitfor.whole import LEAD
def whole(base, words, hold, keep):
    """hold: seconds of silence before half a number is handed over; keep: the same for words with no digit yet."""
    def f(t, j, s, g):
        d = max(LAG, base(t, j, s, g)); ev = words(t); st = lambda i: E.state(which(t), at(ev, t['segs'][i]['b'] + LAG)); now = st(j)
        given = any(st(i) == 'normal' and at(ev, t['segs'][i]['b'] + LAG) and t['segs'][i + 1]['a'] - t['segs'][i]['b'] + Q.ONSET > max(LAG, keep) for i in range(s, j))
        if now == 'complete' or given: return d
        return max(d, hold if now == 'hold' else keep)
    return f
def sent(t):
    """Seconds of audio given to the recogniser: (one piece a pause, the whole answer again at each pause). Longest case: the answer is one long number."""
    g = t['segs']; return sum(x['b'] - x['a'] + LEAD + .25 for x in g), sum(x['b'] - g[0]['a'] + LEAD + .25 for x in g)
if __name__ == '__main__':
    T, P = load(sys.argv[1]); T = [t for t in T if t['kind'] in KINDS]; words = stt('parakeet-grow', json.load(open(sys.argv[2] + '/parakeet-grow.json'))); C = {t['id']: words(t) for t in T}; W = lambda t: C[t['id']]
    lk = Q.lk(P); base = Q.detector(lk, THR, .3, 2.5); sure = Q.surely(lk, THR); who = np.array([t['who'] for t in T]); D = run(T, Q.after_words(base, LAG), SOUND)
    adr = np.array([t['kind'] == 'address' for t in T]); nod = np.array([not E.started(typed(t)[-1][1]) for t in T]); print(f'{len(T)} answers; {nod.sum()} of them hold no digit at all')
    def p(n, r): ci = boot(who, lambda i: 100 * (r['cut'][i].mean() - D['cut'][i].mean()), 300); print(f"{n:34s} jumped in: addresses {100*r['cut'][adr].mean():3.0f}%, phone numbers {100*r['cut'][~adr].mean():3.0f}%, minus defaults {100*(r['cut'].mean()-D['cut'].mean()):+.0f} [{ci[0]:+.0f}, {ci[1]:+.0f}]; wait {r['delay'].mean():.2f} s, over 2.4 s {100*(r['delay'] > 2.4).mean():.0f}%; answers without a digit wait {r['delay'][nod].mean():.2f} s, jumped in {100*r['cut'][nod].mean():.0f}%")
    p('LiveKit defaults', D); p('Patience, 2.5 / 4 s', run(T, drop_in(base, sure, W), SOUND))
    for h, k in [(3, .5), (3, .8), (3, 1.2), (3, 1.6), (2.5, .8), (3.5, .8), (4, .8), (2.5, 1.2), (3.5, 1.2), (4, 1.2)]: p(f'WholeAnswer, hold {h}, keep {k}', run(T, whole(base, W, h, k), SOUND))
    a, b = np.array([sent(t) for t in T]).T; print(f'audio sent to the recogniser for one answer: {a.mean():.1f} s in pieces, {b.mean():.1f} s whole at each pause ({b.sum()/a.sum():.1f} times); longest {a.max():.0f} and {b.max():.0f} s')
