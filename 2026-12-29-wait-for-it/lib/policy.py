"""Play a policy over a caller turn and say what the caller would have heard.

A policy is a function (turn, j, start, pad) -> seconds of silence to wait after segment j ends. `start` is the segment the
current turn is counted from, `pad` how much sound before it the turn detector gets: normally 0.49 s, less when a reply was
started just before (that empties its buffer). The voice detector needs 0.256 s of silence before anything can happen."""
FLOOR = 0.256
PADS = (0.49, 0.25, 0.05)
HEARD, THINK = 0.27, 0.07     # the detector is asked after 0.27 s and needs 0.07 s for each second it hears, up to 2 (measured on this machine)
SMART = 0.224 + 0.045         # the same for smart-turn: asked after 0.224 s, always the same work
ONSET = 0.064          # LiveKit's detector opens a segment after 2 steps of speech

def play(turn, policy, L, ruler='voice'):
    """-> dict(cut, wasted, wait, delay). cut: index of the pause where the reply was heard before the caller went on.
    wait: last word to first sound of the reply that answers the whole turn."""
    segs = turn['segs']; last = max(i for i, s in enumerate(segs) if s['w'])
    if ruler == 'words' and turn['spoken']:      # who was still talking is read from the transcript's word times instead
        sp = turn['spoken']; stop = sp[-1][1]; last = max((i for i, s in enumerate(segs) if s['a'] < stop), default=0)
        after = lambda j: next((a for a, b in sp if a > segs[j]['b'] - 0.05), None)
    else:
        stop = segs[last]['b']; after = lambda j: next((x['a'] for x in segs[j + 1:] if x['w']), None)
    start, wasted, cut, pad = 0, 0, None, PADS[0]
    for j, s in enumerate(segs):
        d = max(FLOOR, policy(turn, j, start, pad)); decide = s['b'] + d; sound = decide + L
        nxt = segs[j + 1]['a'] if j + 1 < len(segs) else None
        if nxt is not None and nxt + ONSET <= decide: continue          # speech or noise came first: the wait starts over
        resume = after(j) if j < last else None
        if resume is None: return dict(cut=cut, wasted=wasted, wait=sound - stop, delay=decide - stop)
        if resume > sound: cut = j if cut is None else cut
        else: wasted += 1
        start = j + 1; pad = min(PADS[0], max(0, nxt - decide))
    raise AssertionError('no end')

def fixed(d): return lambda t, j, s, g: d
def ready(t, j, s, g):
    """Seconds after the last word until LiveKit's detector has answered."""
    return HEARD + THINK * min(2, t['segs'][j]['b'] - t['segs'][s]['a'] + g + HEARD)
def smart_ready(*_): return SMART
def detector(p, thr, lo, hi, ready=ready):
    """p(turn, j, start, pad) -> probability that the turn is over; LiveKit's rule: lo when p >= thr, else hi, never before the answer is there."""
    return lambda t, j, s, g: max(ready(t, j, s, g), lo if p(t, j, s, g) >= thr else hi)
def pick(v, g): return v[min(range(3), key=lambda k: abs(PADS[k] - g))] if isinstance(v, list) else v
def lk(P):
    def f(t, j, s, g):
        q = P[t['id']]['lk']
        return pick(q.get(f'{s},{j}', q[f'0,{j}']), g)
    return f
def st(P): return lambda t, j, s, g: P[t['id']]['st'][j]
def after_words(pol, lag):
    """With speech-to-text in the loop nothing is decided before the caller's words are there, `lag` seconds after the last one."""
    return lambda *a: max(lag, pol(*a))
def hold(pol, waits, state=None, lag=0.5, sure=None):
    """What waitfor/patience.py does. waits: {kind: seconds, or (when the detector is sure, when it isn't)}; a pair needs sure(turn, j, start, pad).
    state(turn, j) -> 'normal' (no digit yet), 'hold' or 'complete'; without it every pause after those questions is held. Complete: the
    ordinary wait again."""
    def f(t, j, s, g):
        d = max(lag, pol(t, j, s, g)); w = waits.get(t['kind'], 0)
        if not w: return d
        x = state(t, j) if state else 'hold'
        if x != 'hold': return d
        return max(d, w if isinstance(w, (int, float)) else w[0] if sure(t, j, s, g) else w[1])
    return f
def surely(p, thr): return lambda *a: p(*a) >= thr
