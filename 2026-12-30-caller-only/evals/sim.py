"""A replay of whole calls with LiveKit's own rules in a loop with the gate (checked against the real thing by whole.py):
the agent has a sentence to say where the recorded agent spoke; LiveKit lets it start only when the line is quiet; a voice of 0.5 s pauses it (not in the first 3 s of an inbound call);
it goes on 2 s after the voice ends. usage: sim.py MIX_DIR HEAR_DIR SPLIT [name=value,... ...]   'off' = LiveKit's defaults; on=0.95 or dur=1.2 are LiveKit's own settings, warm=1.0 its `aec_warmup_duration`, back=1.0 its `false_interruption_timeout`, greet=1 the first sentence can't be stopped until the room is known (2: at all)"""
import json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np
from calleronly.gate import Bar
from evals.gate import loud
from evals.stops import F, WITHIN
def sim(s, p, db, kw, warm, on=.5, dur=.5, back=2., greet=0, think=.5, trace=False, still=None):
    """-> one dict a sentence: start (seconds late, None never), stop (first stop), silent (seconds), put, kept"""
    bar = None if kw is None else Bar(**kw); P = p.tolist(); D = db.tolist(); W = s['talk']; j = 0; st = 'listening'; talk = False; sp = si = 0; first = 0; until = None; idle = 0.; out = []; tr = []; off = max(.01, on - .15); cur = None; mute = False; heard = []
    for i in range(min(len(P), len(D))):
        t = i * F
        if cur is not None and t >= W[j][1]: out.append(cur); cur = None; j += 1; st = 'listening'
        if cur is None and j < len(W):
            a = W[j][0]
            if t >= a: cur = dict(late=None, stops=[], silent=0., n=0); st = 'waiting'; mute = False
            elif t >= a - think and j: st = 'thinking'      # the first sentence is a greeting: it is just said
        x, y = P, D
        if still is not None:                            # an echo is only there while the agent is heard, 0.15 s later; `still` is the line without it
            heard.append(st == 'speaking' and not mute); x, y = (P, D) if any(heard[-9:-4]) else still
        ok = True if bar is None else bar.step(y[i], st, x[i] >= .5); q = x[i] if ok else 0.
        if trace: tr.append((st, ok, bar is not None and len(bar.room) >= bar.need and y[i] >= bar.level(st)) if st == 'speaking' else (st, ok, False))
        if q >= on or (talk and q > off):
            sp += 1; si = 0
            if not talk and sp * F >= .05: talk = True; first = i + 1 - sp
        else:
            si += 1; sp = 0
            if talk and si * F >= .25: talk = False
        if cur is None: continue
        cur['n'] += 1; cur['silent'] += F if st != 'speaking' or mute else 0
        if until == 1e9 and greet == 1 and bar is not None and st == 'speaking' and len(bar.room) >= bar.need and (not talk or t > began + 3): until = max(t, began + warm)
        long = talk and (i + 1 - si - first) * F >= dur
        if st == 'waiting' and j == 0 and greet:         # say(..., allow_interruptions=False), and True again once the room is known (1) or not at all (2)
            st = 'speaking'; cur['late'] = 0.; until = 1e9; began = t
        elif st == 'waiting':
            if until == 1e9: until = 0.
            mute = mute or long                          # a voice was there before the first word: LiveKit pauses the sentence before it is heard
            if not talk:
                st = 'speaking'; idle = 0.; until = t + warm if until is None else until
                if not mute: cur['late'] = t - W[j][0]
        elif mute:                                       # LiveKit says 'speaking', nobody hears it: `back` seconds after the voice ends, and not before
            idle = 0. if talk else idle + F
            if idle >= back: mute = False; cur['late'] = t - W[j][0]
        elif st == 'speaking' and long and t >= until: st = 'paused'; idle = 0.; cur['stops'].append(t)
        elif st == 'paused':
            idle = 0. if talk else idle + F
            if idle >= back: st = 'speaking'
    if cur is not None: out.append(cur)
    return (out, tr) if trace else out
def judge(s, out):
    """Sentences without the caller: late start, stopped, silent share. Sentences the caller speaks over: did it stop for the caller, within 1.5 s, having been speaking until then?"""
    r = []
    for (a, b), o in zip(s['talk'], out):
        u = [u for u in s['put'] if a <= u['a'] < b]
        if not u: r.append(dict(free=1, who=s['who'], late=o['late'], stop=bool(o['stops']), silent=o['silent'], sec=o['n'] * F))
        else:
            x = u[0]['a']; before = [t for t in o['stops'] if t < x]; hit = [t - x for t in o['stops'] if x <= t <= x + WITHIN]
            r.append(dict(free=0, who=s['who'], kept=bool(hit), delay=min(hit) if hit else None, spoiled=o['late'] is None or a + o['late'] > x or bool(before)))
    return r
def load(s, d, v):
    p = np.load(f"{v}/off-mix/{s['id']}.npy"); return p, loud(np.load(f"{d}/{s['id']}.npz")['mix'])
def parse(x):
    """'up=9,on=0.95' -> (options of the gate or None, options of LiveKit)"""
    kw = {k: None if v == 'None' else float(v) if '.' in v else int(v) for k, v in (y.split('=') for y in x.replace('off', '').split(',') if y)}; lk = {k: kw.pop(k) for k in ('on', 'dur', 'warm', 'back', 'greet') if k in kw}
    return (None if x.startswith('off') else kw), lk
def one(a):
    s, d, v, K = a; p, db = load(s, d, v); q = None
    if s['kind'] == 'echo': q = np.load(f"{v}/quiet/{s['sid']}-clean.npy").tolist(), loud(np.load(f"{d}/{s['id']}.npz")['clean']).tolist()
    return s['id'], [{io: judge(s, sim(s, p, db, kw, lk.get('warm', w), still=q, **{k: x for k, x in lk.items() if k != 'warm'})) for io, w in (('in', 3.), ('out', 0.))} for kw, lk in K]
def go(S, d, v, K):
    with mp.get_context('fork').Pool(4) as p: return dict(p.imap_unordered(one, [(s, d, v, K) for s in S], chunksize=4))
def sums(r):
    f = [x for x in r if x['free']]; k = [x for x in r if not x['free']]; m = lambda y: 100 * float(np.mean(y)) if len(y) else 0.
    return dict(n=len(f), stop=m([x['stop'] for x in f]), late=m([x['late'] is None or x['late'] > 1 for x in f]), never=m([x['late'] is None for x in f]), silent=100 * sum(x['silent'] for x in f) / max(1e-9, sum(x['sec'] for x in f)), k=len(k), kept=m([x['kept'] for x in k]), missed=m([not x['kept'] and not x['spoiled'] for x in k]), delay=float(np.median([x['delay'] for x in k if x['kept']] or [0])))
if __name__ == '__main__':
    d, v, sp, *A = sys.argv[1:]; S = [s for s in json.load(open(f'{d}/scenes.json')) if s['split'] in sp.split(',')]; R = go(S, d, v, [parse(x) for x in A])
    print(sp, '| sil: share of its speaking time the agent is silent; late: starts over 1 s late; stop: stopped for nothing; kept: real interruptions it stops for (all in %)')
    for i, x in enumerate(A):
        for io in ('in', 'out'):
            print(f'{x:26}{io:4}', ' | '.join(f"{k} sil {z['silent']:3.0f} late {z['late']:3.0f} stop {z['stop']:3.0f} kept {z['kept']:3.0f}" for k in dict.fromkeys(s['kind'] for s in S) for z in [sums([y for s in S if s['kind'] == k for y in R[s['id']][i][io]])]))
