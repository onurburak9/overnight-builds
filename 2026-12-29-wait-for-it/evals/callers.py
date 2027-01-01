"""Is the long pause a habit of a few callers, or of the question? usage: callers.py WORK_DIR"""
import collections, json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np
from evals.score import boot
T = json.load(open(f'{sys.argv[1]}/turns.json')); W = lambda t: [s for s in t['segs'] if s['w']]
gaps = lambda t: [b['a'] - a['b'] for a, b in zip(W(t), W(t)[1:])]
long = np.array([max(gaps(t) or [0]) > 1 for t in T]); who = np.array([t['who'] for t in T]); kind = np.array([t['kind'] for t in T]); n = np.array([sum(len(s['w']) for s in t['segs']) for t in T])
for k in ('address', 'phone number'):
    m = kind == k; by = {w: long[m & (who == w)] for w in np.unique(who[m])}; big = {w: v for w, v in by.items() if len(v) >= 5}; r = np.array(sorted(v.mean() for v in big.values()))
    other = (kind != 'address') & (kind != 'phone number')
    print(f"{k}: {m.sum()} answers, {100*long[m].mean():.0f}% with a pause over 1 s, {boot(who[m], lambda i: 100*long[m][i].mean(), 400).round(0)}; {len(by)} callers")
    print(f"   callers with 5 or more: {len(big)}; their shares run from {100*r[0]:.0f}% to {100*r[-1]:.0f}%, middle {100*np.median(r):.0f}%; {sum(r > .25)} of them pause in more than a quarter of answers")
    print(f"   same callers, other questions: {100*np.mean([long[other & (who == w)].mean() for w in big]):.0f}%; callers who pause more here than elsewhere: {sum(v.mean() > long[other & (who == w)].mean() for w, v in big.items())} of {len(big)}")
    print(f"   other answers of the same length (as many words, within 2): {100*np.mean([long[q].mean() for x in n[m] for q in [other & (abs(n - x) <= 2)] if q.sum() >= 10]):.0f}%")
    top = sorted(by.values(), key=len)[-5:]; print(f"   five busiest callers give {sum(map(len, top))} answers; without them {100*np.concatenate([v for v in sorted(by.values(), key=len)[:-5]]).mean():.0f}%")
    x = np.array([g for t in T if t['kind'] == k for g in gaps(t)]); print('   pauses inside: median %.1f, nine in ten under %.1f, longest %.1f s' % (np.median(x), np.percentile(x, 90), x.max()))
