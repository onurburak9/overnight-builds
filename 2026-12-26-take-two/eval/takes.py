"""Several takes by one player: one real human timing, varied per take, with planted events.
python3 eval/takes.py OUT N SEED  -> NNk.wav (k = take 0..2) + truth.json"""
import sys, os, json, glob, random, numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import *

def humanise(notes, marks, rng, end):
    """Another go by the same player: pace drifts, notes land a little off, some are missed or wrong."""
    K = np.arange(0, end + 10, 5.0); sp = np.exp(np.cumsum(np.array([rng.gauss(0, .025) for _ in K])) * .9 + rng.uniform(-.06, .06))
    sp = np.clip(sp, .82, 1.2); fine = np.arange(0, end + 5, .05); T = np.concatenate([[0], np.cumsum(.05 * np.interp(fine, K, sp))])
    f = lambda t: float(np.interp(t, np.arange(len(T)) * .05, T))
    n, m = stretch(notes, marks, f); out = []
    for a, b, p, v, *r in n:
        if rng.random() < .015: continue
        if rng.random() < .015: p += rng.choice([-2, -1, 1, 2])
        j = rng.gauss(0, .014); out.append([max(0, a + j), b + j, p, min(127, max(20, v * rng.uniform(.8, 1.2))), *r])
    return out, m

def make(out, N, seed, secs=70):
    os.makedirs(out, exist_ok=True); rng = random.Random(seed)
    src = [f for f in sorted(glob.glob(f'{D}/asap/Bach/*/*/*.mid') + glob.glob(f'{D}/asap/Haydn/*/*/*.mid') + glob.glob(f'{D}/asap/Schumann/*/*/*.mid')) if 'midi_score' not in f and os.path.exists(f[:-4] + '_annotations.txt')]
    rng.shuffle(src); truth = []
    for q in range(N):
        f = src[q % len(src)]; B = beats(f[:-4] + '_annotations.txt'); t0 = B[0]
        base = [[a - t0 + 1, b - t0 + 1, p, v] for a, b, p, v in load_midi(f) if t0 - .05 <= a < t0 + secs]
        marks = [(k, float(x - t0 + 1)) for k, x in enumerate(B) if x < t0 + secs]; end = base[-1][0] + 1
        ons = sorted({round(n[0], 3) for n in base}); common = None
        if rng.random() < .6:                              # taking your time, in every take
            c = rng.choice([o for o in ons if 8 < o < end - 8]); w = rng.uniform(1, 2.5); k = rng.uniform(1.5, 2.2)
            g = lambda t: t + (k - 1) * min(max(t - c, 0), w); base, marks = stretch(base, marks, g); common = [marks[int(np.argmin([abs(x - c) for _, x in marks]))][0], (k - 1) * w]
        takes = []
        kind = rng.choice(['guitar-acoustic', 'guitar-nylon'])
        for j in range(3):
            n, m = humanise(base, marks, rng, end + 4); ev = []; e = n[-1][0]
            want = rng.choice([[], ['break'], ['restart'], ['break', 'restart'], ['restart', 'break']])
            t = rng.uniform(6, 20)
            for w in want:
                on = sorted(x[0] for x in n if t <= x[0] < t + 6)
                if not on: continue
                x = rng.choice(on)
                if w == 'break':
                    d = rng.uniform(.6, 3); r = rng.random() < .5; n, m = add_break(n, m, x, d, r); ev.append(dict(kind='break', at=x, len=d, ringing=r))
                else:
                    back = min(rng.uniform(.6, 8), x - 2); p = rng.uniform(.1, 1.2); st = min((y[0] for y in n if y[0] >= x - back), default=x - back); back = x - st
                    if back < .4: continue
                    n, m = add_restart(n, m, x, back, p); ev.append(dict(kind='restart', at=x, back=back, pause=p, resume=x + p)); 
                t = x + (ev[-1]['len'] if w == 'break' else back + p) + rng.uniform(8, 16)
            sf.write(f'{out}/{q:02d}{j}.wav', render(n, kind, rng.uniform(.3, 1.4), rng.uniform(.05, .4), rng.uniform(18, 35), rng.choice(['pink', 'white']), rng.randrange(1 << 30)), SR)
            takes.append(dict(events=ev, marks=m, dur=e))
        truth.append(dict(id=q, piece='/'.join(f.split('/')[-4:]), common=common, takes=takes))
    json.dump(truth, open(f'{out}/truth.json', 'w')); print(out, N)
if __name__ == '__main__': make(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
