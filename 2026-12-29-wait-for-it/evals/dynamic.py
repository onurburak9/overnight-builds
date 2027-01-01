"""LiveKit's "dynamic" endpointing, through its own class: it learns the shortest wait from the pauses of this call so far.
Fed with the real call (caller's segments, the human agent's speech). usage: dynamic.py WORK_DIR"""
import collections, json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from livekit.agents.voice.endpointing import DynamicEndpointing
from evals.score import *
from evals.make_turns import call
def learned(w, T, lo, hi):
    D = {}; by = collections.defaultdict(list)
    for t in T: by[t['sid']].append(t)
    for sid, ts in by.items():
        s, *_ = call(w, sid); e = DynamicEndpointing(lo, hi); ev = []
        for u in s['agent']:
            if u['w']: ev += [(u['a'], 0, 'as'), (u['b'], 1, 'ae')]
        for u in s['caller']: ev += [(u['a'], 2, 'us'), (u['b'], 3, 'ue')]
        at = {}; talking = False
        for x, _, k in sorted(ev):
            if k == 'as': e.on_start_of_agent_speech(x); talking = True
            elif k == 'ae': e.on_end_of_agent_speech(x); talking = False
            elif k == 'us': e.on_start_of_speech(x, overlapping=talking)
            else: e.on_end_of_speech(x); at[round(x, 3)] = e.min_delay
        for t in ts: D[t['id']] = [at[round(g['b'], 3)] for g in t['segs']]
    return D
if __name__ == '__main__':
    w = sys.argv[1]; T, P = load(w); lk = Q.lk(P); R = {}
    for L in (.7,):
        R['fixed'] = run(T, Q.detector(lk, THR, .3, 2.5), L); show('LiveKit detector, fixed 0.3/2.5', R['fixed'])
        D = learned(w, T, .3, 2.5); R['dyn'] = run(T, lambda t, j, s, g: max(Q.ready(t, j, s, g), D[t['id']][j] if lk(t, j, s, g) >= THR else 2.5), L); show('LiveKit detector, dynamic 0.3/2.5', R['dyn'])
        m = R['dyn']['delay'].mean(); best = min(np.arange(.26, 2, .02), key=lambda x: abs(run(T, Q.detector(lk, THR, x, 2.5), L)['delay'].mean() - m)); R['same'] = run(T, Q.detector(lk, THR, best, 2.5), L); show(f'LiveKit detector, fixed {best:.2f}/2.5 (same mean)', R['same'])
        who = np.array([t['who'] for t in T]); f = lambda i: 100 * (R['dyn']['cut'][i].mean() - R['same']['cut'][i].mean()); print('dynamic minus fixed at the same mean wait', round(f(np.arange(len(T))), 2), boot(who, f).round(2))
        x = np.concatenate([D[t['id']] for t in T]); print('learned wait: median %.2f, 90%% %.2f' % (np.median(x), np.percentile(x, 90)))
