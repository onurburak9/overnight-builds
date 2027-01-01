import json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.score import *
from evals.simple import state
T, P = load(sys.argv[1]); lk, st = Q.lk(P), Q.st(P); C = []
def pol(s):
    d = Q.fixed(s['lo']) if s['use'] == 'silence' else Q.detector(lk, s.get('thr', THR), s['lo'], max(s['lo'], s['hi'])) if s['use'] == 'livekit' else Q.detector(st, .5, s['lo'], max(s['lo'], s['hi']), Q.smart_ready)
    p, thr = (lambda *_: 1, 0) if s['use'] == 'silence' else (lk, s.get('thr', THR)) if s['use'] == 'livekit' else (st, .5)
    return Q.hold(d, {k: (s['hold'], max(s['hold'], s.get('hold2', 0))) for k in s.get('slow', [])}, state if s.get('stop') else None, s.get('lag', 0), Q.surely(p, thr))
for s, L in [(dict(use='silence', lo=.5, hi=0), .7), (dict(use='livekit', lo=.3, hi=2.5), .7), (dict(use='livekit', lo=.3, hi=2.5), 0), (dict(use='smart', lo=.224, hi=3), .7),
             (dict(use='livekit', lo=.4, hi=1.6, slow=['address', 'phone number'], hold=2.0), 1.0), (dict(use='livekit', lo=.3, hi=2.5, slow=['address', 'phone number'], hold=2.5, hold2=4.0, stop=True, lag=.5), .7),
             (dict(use='livekit', lo=.3, hi=2.5, thr=.6, lag=.3, slow=['address'], hold=3.0, stop=True), .5), (dict(use='smart', lo=.6, hi=1.5, lag=.5, slow=['phone number'], hold=2.5, hold2=3.5, stop=True), .7)]:
    R = [Q.play(t, pol(s), L) for t in T]; C.append(dict(set=s, L=L, r=[[-1 if r['cut'] is None else r['cut'], r['wasted'], r['delay']] for r in R]))
json.dump(C, open(sys.argv[2], 'w'))
