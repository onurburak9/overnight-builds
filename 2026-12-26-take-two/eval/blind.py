"""Held-out takes, written without sight of the detector: songs composed here, three takes each, planted events.
TT_DATA=/tmp/d python3 eval/blind.py OUT N SEED  -> NNk.wav (k = take 0..2) + truth.json
A take is played in passes over the score. Notes are picked by score position (beats), never by time, so
an edit can't split a strum. Times are written down as each pass is laid out and later passes only append.
  break:   at = last note struck before the hold, len = time inserted before the next note
  restart: at = playing stops, resume = replay's first note, pause = resume - at,
           back = (score time reached at `at`) - (score time of the replay's first note)
  dur = length of the wav in seconds."""
import os, sys, json, random, numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import render, SR

OPEN = [40, 45, 50, 55, 59, 64]
FRETS = dict(C='x32010', G='320003', Am='x02210', Em='022000', D='xx0232', F='133211', Dm='xx0231', E='022100', A='x02220',
             Bm='x24432', B7='x21202', Fmaj7='xx3210', Cadd9='x32030', Dsus4='xx0233', A7='x02020', E7='020100', D7='xx0212',
             G7='320001', Em7='022030', Gm='355333', Bb='x13331', Fsm='244222', Asus2='x02200')
LOOPS = {  # by key: scale root + common loops
    'C': (0, ['C Am F G', 'Am F C G', 'C Em Am F C G F G', 'Dm G7 C Am', 'C G Am Em F C Dm G']),
    'G': (7, ['G D Em C', 'Em C G D', 'G Cadd9 Em7 Dsus4', 'G Bm C D Em C Am D7', 'G G C C D7 D7 G D7']),
    'D': (2, ['D A Bm G', 'Bm G D A', 'D Fsm G A7 Bm G Em7 A7', 'D D G D A7 A7 D A7']),
    'Am': (0, ['Am G Fmaj7 E7', 'Am Dm E7 Am', 'Am C G Dm Fmaj7 C E7 E7', 'Am Em Fmaj7 C Dm Am E7 Am']),
    'A': (9, ['A D E A', 'A Fsm D E', 'A E Fsm D A D E7 A', 'Asus2 Asus2 D E7'])}

def shape(ch, capo): return [None if c == 'x' else o + int(c) + capo for o, c in zip(OPEN, FRETS[ch])]
def loop(r):
    k = r.choice(list(LOOPS)); root, L = LOOPS[k]; return r.choice(L).split(), root
# a note is [beat, length, pitch, vel, seconds after the beat]
def strum(at, ln, sh, vel, down, gap, few=0):
    s = [p for p in sh if p is not None]; s = s if down else s[::-1]
    if few: s = s[:few]
    return [[at, ln, p, vel * (1 - .03 * i), i * gap] for i, p in enumerate(s)]

def arp_pattern(r, bpb, step):
    """String choices per step: thumb on the bass, fingers above; r decides once so the bar repeats."""
    n = int(round(bpb / step)); fam = r.choice([[3, 4, 5, 4], [3, 4, 3, 5], [5, 4, 3, 4], [2, 3, 4, 5, 4, 3], [2, 4, 3, 5]])
    pat = [fam[(i - 1) % len(fam)] for i in range(n)]; pat[0] = 'b'
    if n >= 8 and r.random() < .7: pat[n // 2] = 'a'
    if r.random() < .3: pat[-1] = None
    return pat
def arp_bar(at, sh, pat, step, bpb, top=None, vel=78):
    s = [p for p in sh if p is not None]; out = []
    for i, w in enumerate(pat):
        if w is None: continue
        if w == 'b': p, v = s[0], vel + 14
        elif w == 'a': p, v = s[1], vel + 6
        else: p, v = sh[w] if sh[w] is not None else s[-1], vel
        out.append([at + i * step, min(bpb - i * step, 2.0), p, v, 0])
    if top is not None: out.append([at, bpb * .8, top, vel + 18, .008])
    return out

def scale_notes(root, capo, minor_ok=True):
    maj = [0, 2, 4, 5, 7, 9, 11]; return [p for p in range(59 + capo, 80) if (p - root - capo) % 12 in maj]
def phrase(r, sc, sh, bars, bpb, slow=False):
    """One tune over the given shapes: chord tones on strong beats, steps between."""
    out = []; i = r.randrange(3, len(sc) - 4)
    cells = {4: [[1, 1, 1, 1], [1.5, .5, 1, 1], [2, 1, 1], [.5, .5, 1, 2], [1, .5, .5, 2], [3, 1]], 3: [[1, 1, 1], [2, 1], [1.5, .5, 1], [1, .5, .5, 1]]}[bpb]
    if slow: cells = {4: [[4], [2, 2], [3, 1], [2, -2]], 3: [[3], [2, 1], [2, -1]]}[bpb]
    rh = [r.choice(cells) for _ in range(2)]
    for b in range(bars):
        t = 0; c = rh[b % 2] if r.random() < .7 else r.choice(cells)
        if b == bars - 1: c = [bpb - 1, -1] if r.random() < .5 else [bpb]
        for k, d in enumerate(c):
            if d < 0: t -= d; continue
            i = min(len(sc) - 1, max(0, i + r.choice([-2, -1, -1, 1, 1, 2])))
            if k == 0:
                tones = {p % 12 for p in sh[b] if p is not None}; i = min(range(len(sc)), key=lambda j: (sc[j] % 12 not in tones, abs(j - i)))
            out.append([b * bpb + t, d * .95, sc[i], 98 if k == 0 else 88, 0]); t += d
    return out
def put(out, part, at): out += [[a + at, *x] for a, *x in part]

def compose(kind, r):
    capo = r.choice([0, 0, 0, 2, 3, 4]); chords, root = loop(r); L = len(chords); sh = [shape(c, capo) for c in chords]; out = []
    secs = r.uniform(62, 92); gap = r.uniform(.010, .025); bpb = 4
    if kind == 'arpeggio':
        bpm = r.uniform(66, 118); bpb = r.choice([4, 4, 3]); step = .5 if bpm > 84 or r.random() < .5 else .25
        pats = [arp_pattern(r, bpb, step)]
        if r.random() < .5: pats.append(arp_pattern(r, bpb, step))
        rounds = max(2, round(secs * bpm / 60 / bpb / L)); bars = rounds * L
        for b in range(bars): put(out, arp_bar(0, sh[b % L], pats[(b // (2 * L)) % len(pats)], step, bpb), b * bpb)
    elif kind == 'strum':
        bpm = r.uniform(84, 130)
        pats = [r.choice(['D...D...D...D...', 'D...D.U...U.D.U.', 'D...D.U.D.D.U...', 'D.....U...U.D...', 'D.D.D.U.D.D.D.U.']) for _ in range(2)]
        rounds = max(2, round(secs * bpm / 60 / 4 / L)); bars = rounds * L
        for b in range(bars):
            pat = pats[(b // L) % 4 == 2]; hits = [i for i, c in enumerate(pat) if c != '.']
            for i in hits:
                nx = min([h for h in hits if h > i] + [16]); dn = pat[i] == 'D'
                put(out, strum(i / 4, (nx - i) / 4, sh[b % L], (92 if i % 8 == 0 else 78) - (0 if dn else 14), dn, gap, 0 if dn else 4), b * 4)
    elif kind == 'melody':
        bpm = r.uniform(72, 120); bpb = r.choice([4, 3]); sc = scale_notes(root, capo)
        if L == 4: sh = sh * 2
        A, B = phrase(r, sc, sh, 8, bpb), phrase(r, sc, sh[4:] + sh[:4], 8, bpb); bars = 0; form = 'AABA' * 4
        for f in form:
            put(out, A if f == 'A' else B, bars * bpb); S = sh if f == 'A' else sh[4:] + sh[:4]
            for b in range(8):
                s = [p for p in S[b] if p is not None]
                put(out, [[0, bpb * .5, s[0], 76, 0], [2 if bpb == 4 else 1, 1.5, s[1], 62, 0]] + ([[2, 1, s[2], 60, 0]] if bpb == 3 else []), (bars + b) * bpb)
            bars += 8
            if bars * bpb * 60 / bpm > secs - 8: break
    elif kind == 'slow':
        bpm = r.uniform(60, 76); bpb = r.choice([4, 3]); sc = scale_notes(root, capo); P = phrase(r, sc, sh, L, bpb, True); Q = phrase(r, sc, sh, L, bpb, True)
        rounds = max(2, round(secs * bpm / 60 / bpb / L)); bars = rounds * L; rest = r.randrange(L)
        for q in range(rounds):
            put(out, P if q % 3 != 2 else Q, q * L * bpb)
            for b in range(L):
                s = [p for p in sh[b] if p is not None]
                if b == rest: put(out, [[0, 1.5, s[0], 80, 0]], (q * L + b) * bpb); continue
                put(out, [[0, bpb, s[0], 82, 0], [1, bpb - 1, s[1], 60, 0], [1, bpb - 1, s[2], 58, .012]], (q * L + b) * bpb)
    elif kind == 'form':
        bpm = r.uniform(80, 126); c2, _ = loop(r); c2 = (c2 * 2)[:4] if r.random() < .5 else (c2 * 2)[:8]; s2 = [shape(c, capo) for c in c2]
        V8 = (sh * 2)[:8]; tune = phrase(r, scale_notes(root, capo), V8, 8, 4); p1, p2 = arp_pattern(r, 4, .5), arp_pattern(r, 4, .5); bars = 0
        ch = r.choice(['D...D.U...U.D.U.', 'D...D...D.D.D...', 'D.....D.U...D.U.'])
        for sec in 'IVCVCOVC':
            if sec in 'IO': 
                for b in range(4): put(out, arp_bar(0, V8[b], p1, .5, 4), (bars + b) * 4)
                bars += 4
            elif sec == 'V':
                put(out, tune, bars * 4)
                for b in range(8): put(out, arp_bar(0, V8[b], p2, .5, 4, vel=62), (bars + b) * 4)
                bars += 8
            else:
                for b in range(8):
                    hits = [i for i, c in enumerate(ch) if c != '.']
                    for i in hits:
                        nx = min([h for h in hits if h > i] + [16]); put(out, strum(i / 4, (nx - i) / 4, s2[b % len(s2)], 90 if i % 8 == 0 else 74, ch[i] == 'D', gap, 0 if ch[i] == 'D' else 4), (bars + b) * 4)
                bars += 8
            if bars * 240 / bpm > secs - 4: break
    else:  # hammer: picked riff, some notes slurred on quietly from a fret or two below
        bpm = r.uniform(70, 104); riffs = []
        for s in sh:
            st = [p for p in s if p is not None]; m = [[0, 1.5, st[0], 94, 0]]; t = .5
            while t < 4:
                p = r.choice(st[2:]); w = r.choice([.5, .5, 1])
                if r.random() < .4: m += [[t, .25, p - 2, 82, 0], [t + .25, w - .2, p, 40, 0]]
                else: m.append([t, w, p, 78, 0])
                if t == 2 or r.random() < .15: m.append([t, 1, st[1], 80, 0])
                t += w
            riffs.append(m)
        rounds = max(2, round(secs * bpm / 60 / 4 / L)); bars = rounds * L
        for b in range(bars): put(out, riffs[b % L], b * 4)
    out += strum(bars * bpb, bpb, sh[0], 82, True, gap * 1.5)
    seen, res = set(), []
    for n in sorted(out):
        if (n[0], n[2]) not in seen and n[2]: seen.add((n[0], n[2])); res.append(n)
    return res, bars * bpb, bpb, bpm, f'{kind}: {" ".join(chords)} {bpb}/4 {bpm:.0f}bpm capo{capo} {bars}bars'

def clock(r, bpm, end, common):
    """beat -> seconds in the clean take: own tempo, slow wander, and the shared slow-down."""
    g = np.arange(0, end + 16, .02); w = np.full(len(g), r.uniform(.945, 1.055)); L = len(g) * .02
    for per in (r.uniform(50, 90), r.uniform(20, 40), r.uniform(9, 16)): w *= 1 + r.uniform(.004, .016) * np.sin(2 * np.pi * (g / per + r.random()))
    d = .02 * 60 / bpm * w
    if common:
        b, x, wide = common; k = (g >= b) & (g < b + wide); h = np.where(k, 1 + (g - b) / wide, 0); d = d + x * r.uniform(.85, 1.15) * h / h.sum()
    T = np.concatenate([[0], np.cumsum(d)]) + r.uniform(.3, 1.8); G = np.arange(len(T)) * .02
    return lambda b: float(np.interp(b, G, T))

def play(score, end, f, evs, r, hum):
    """Lay out passes. evs: (beat, kind, params) in playing order. Returns notes, events, marks, or None if a rule breaks."""
    pos = sorted({n[0] for n in score}); notes, truth, marks = [], [], {}; off = 0.; start = 0; npass = 0; ready = f(0)
    cuts = list(evs) + [(None, None, None)]
    for x, kind, q in cuts:
        stopb = x if x is not None else 1e9
        if stopb <= start: return None
        for b in range(int(np.ceil(start)), end + 1):
            if b < stopb: marks[b] = f(b) + off
        jpos = {}; seg = []
        for a, ln, p, v, s in score:
            if not start <= a < stopb: continue
            first = a == start
            if a not in jpos: jpos[a] = r.gauss(0, hum['j'])
            if not first and r.random() < hum['miss']: continue
            if r.random() < hum['wrong']: p += r.choice([-2, -1, 1, 2])
            on = f(a) + off + s + jpos[a] + r.gauss(0, hum['j'] / 3)
            acc = hum['acc'][int(a) % len(hum['acc'])] * r.uniform(.88, 1.12)
            seg.append([on, max(on + .05, f(a + ln) + off), p, min(120, v * acc), None, a, npass])
        if not seg: return None
        if truth and truth[-1]['kind'] == 'restart' and 'resume' not in truth[-1]:   # settle the replay's first note
            e = truth[-1]; e['resume'] = min(n[0] for n in seg); e['pause'] = e['resume'] - e['at']; e['back'] = e.pop('_m') - (e['resume'] - off)
            if e['pause'] < 0 or e['back'] < .4: return None
            for n in notes:
                if n[4] == 'ring': n[4] = e['resume'] + .04
        notes += seg; last = max(n[0] for n in seg)
        if x is None: break
        lastpos = max(n[5] for n in seg)
        now = f(x) + off
        if kind == 'break':
            sounding = [n for n in notes if n[6] == npass and n[1] > now - .5]
            ring = q['ringing'] and bool(sounding)
            if ring:
                for n in sounding: n[1] += q['len']
            else:
                for n in notes:
                    if n[4] is None: n[4] = now + .04
            ev = dict(kind='break', at=last, len=q['len'], ringing=ring, beat=x); off += q['len']; start = x
            if last < ready + 4: return None
            ready = now + q['len'] + 2.2
        else:
            at = now
            if q['how'] == 'cut': at = min(now, last + q['tail'])
            elif q['how'] == 'wrong':
                src = next(n for n in score if n[0] == x); on = now + r.gauss(0, .008); at = on + q['tail'] + .06
                notes.append([on, at, src[2] + r.choice([-2, -1, 1, 2]), 84, None, None, npass])
            if at <= last: return None
            if last < ready + 4: return None
            for n in notes:
                if n[4] is None: n[1] = min(n[1], at); n[4] = 'ring' if q['ring'] else at + .04
            s = q['to']; ev = dict(kind='restart', at=at, beat=x, to=s, how=q['how']); ev['_m'] = at - off
            off = at + q['pause'] + .02 - f(s); start = s; ready = f(s) + off + 2.2
        truth.append(ev); npass += 1
    if truth:
        e = truth[-1]; t = e['resume'] if e['kind'] == 'restart' else e['at'] + e['len']
        if last - t < 4 or truth[0]['at'] < 4: return None
        for a, b in zip(truth, truth[1:]):
            if b['at'] - (a['resume'] if a['kind'] == 'restart' else a['at'] + a['len']) < 6: return None
    return notes, truth, sorted(marks.items())

def plan(r, pos, end, bpb, shared, n):
    ev = []; cand = [p for p in pos if 3 < p < end - 3]
    xs = [r.choice(cand) for _ in range(n)]
    if shared is not None and n: xs[r.randrange(n)] = shared
    if r.random() < .75: xs.sort()
    for x in xs:
        if r.random() < .5: ev.append((x, 'break', dict(len=round(r.uniform(.6, 3.5), 3), ringing=r.random() < .5)))
        else:
            how = r.choice(['plain', 'plain', 'cut', 'wrong']); u = r.random()
            if u < .35: to = np.floor(x - r.choice([1, 1, 2, 3]))                                        # a beat or a few
            elif u < .75: to = (np.ceil(x / bpb) - r.choice([1, 1, 2])) * bpb                             # this bar or the one before
            else: to = (np.ceil(x / bpb) - r.choice([3, 4, 4, 6, 8])) * bpb
            to = min(p for p in pos if p >= max(0, to))
            if to >= x: to = max(p for p in pos if p < x)
            ev.append((x, 'restart', dict(to=to, how=how, tail=r.uniform(.07, .3), pause=r.choice([0, r.uniform(0, .5), r.uniform(.2, 1.5)]), ring=r.random() < .3)))
    return ev

def check(notes, ev, marks, f):
    """Truth against the finished note list alone, plus the clean clock for how long the written gap was."""
    on = np.array(sorted(n[0] for n in notes)); bad = []
    for e in ev:
        a = e['at']
        if e['kind'] == 'break':
            if np.abs(on - a).min() > 1e-9: bad.append('no note at hold')
            nx = on[on > a + 1e-9][0]; prev = max(n[5] for n in notes if n[0] <= a + 1e-9 and n[5] is not None and n[0] > a - .08)
            nb = min((n for n in notes if n[0] > a + 1e-9), key=lambda n: n[0])[5]
            if abs((nx - a) - (f(nb) - f(prev)) - e['len']) > .13: bad.append(f'hold len {nx - a:.2f} {e["len"]:.2f}')
        else:
            t = e['resume']
            if np.abs(on - t).min() > 1e-9 or ((on > a + 1e-9) & (on < t - 1e-9)).any(): bad.append('restart gap not empty')
            if abs(t - a - e['pause']) > 1e-9: bad.append('pause')
            # replay: each replayed note has its earlier twin pause + back before it, plus any event the replay jumps over
            k = ev.index(e) + 1; lo = [n for n in notes if n[6] == k and n[0] < t + min(e['back'], 8) - .1]; good = found = 0
            for n in lo:
                tw = [m for m in notes if m[6] < k and m[5] == n[5] and m[2] == n[2]]
                if not tw: continue                                        # missed or wrong in one of the two passes
                m = max(tw, key=lambda m: m[6]); over = ev[m[6]:k - 1]; found += 1
                good += abs(n[0] - m[0] - e['pause'] - e['back'] - sum(o['len'] if o['kind'] == 'break' else o['pause'] + o['back'] for o in over)) < .09
            e['_n'] = (found, len(lo)); 
            if good < found: bad.append(f'replay {good}/{found}/{len(lo)}')
    m = np.array([x for _, x in marks]); assert (np.diff(m) > 0).all()
    lo = [0] + [e['beat'] if e['kind'] == 'break' else e['to'] for e in ev]; hi = [e['beat'] for e in ev] + [1e9]; off = []
    for b, t in marks:
        k = max(k for k in range(len(lo)) if lo[k] <= b < hi[k]); h = [n[0] for n in notes if n[6] == k and n[5] == b]
        if h: off.append(min(h) - t)                                       # no note: it was missed in the last pass
    if np.abs(off).max() > .15: bad.append(f'mark {np.abs(off).max():.2f}')
    return bad

def make(out, N, seed):
    os.makedirs(out, exist_ok=True); r = random.Random(seed); truth = []; bad = []; weak = []
    kinds = ['arpeggio', 'strum', 'melody', 'slow', 'form', 'hammer']; r.shuffle(kinds)
    for q in range(N):
        while True:
            score, end, bpb, bpm, name = compose(kinds[q % 6], r)
            if 58 < end * 60 / bpm < 98: break
        pos = sorted({n[0] for n in score}); common = None
        if (q + seed) % 2 == 0: common = (r.randrange(int(end * .15), int(end * .9)), r.uniform(.8, 2.4), r.choice([1, 2, bpb]))
        shared = r.choice([p for p in pos if 12 < p < end - 12]) if r.random() < .45 else None; pair = r.sample(range(3), 2)
        takes = []; box = r.choice(['guitar-acoustic', 'guitar-nylon']); same = r.random() < .6
        for j in range(3):
            f = clock(r, bpm, end, common); want = r.choices([0, 1, 2, 3], [2, 3, 3, 2])[0]
            if shared is not None and j in pair: want = max(1, want)
            hum = dict(j=r.uniform(.005, .014), miss=r.uniform(.003, .02), wrong=r.uniform(.002, .012), acc=[r.uniform(.88, 1.12) for _ in range(bpb)])
            got = None
            while got is None: got = play(score, end, f, plan(r, pos, end, bpb, shared if j in pair else None, want), r, hum)
            notes, ev, marks = got; b = check(notes, ev, marks, f)
            bad += [(q, j, x) for x in b]; weak += [e.pop('_n') for e in ev if '_n' in e]
            y = render([[a, b, p, v] + ([d] if d is not None else []) for a, b, p, v, d, *_ in notes], box if same else r.choice(['guitar-acoustic', 'guitar-nylon']),
                       r.uniform(.2, 1.5), r.uniform(.03, .45), r.uniform(15, 35), r.choice(['pink', 'white']), r.randrange(1 << 30), tail=r.uniform(.3, 2))
            if r.random() < .35:
                y = sosfilt(butter(2, r.uniform(120, 300), 'high', fs=SR, output='sos'), sosfilt(butter(4, r.uniform(3000, 5500), 'low', fs=SR, output='sos'), y))
            y = y / np.abs(y).max() * 10 ** (r.uniform(-20, -1) / 20)
            sf.write(f'{out}/{q:02d}{j}.wav', y.astype(np.float32), SR, subtype='PCM_16')
            takes.append(dict(events=ev, marks=[[int(b), t] for b, t in marks], dur=len(y) / SR))
        truth.append(dict(id=q, piece=name, common=[common[0], common[1]] if common else None, takes=takes))
    json.dump(truth, open(f'{out}/truth.json', 'w'), default=float)
    print(out, 'problems:', bad, 'replays checked:', len(weak), 'notes', sum(a for a, _ in weak), 'of', sum(b for _, b in weak), 'no twin at all:', sum(a == 0 for a, _ in weak))
if __name__ == '__main__': make(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
