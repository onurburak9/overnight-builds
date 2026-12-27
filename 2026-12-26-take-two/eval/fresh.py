"""Independent held-out takes with known truth (written without looking at the tool).

  TT_DATA=/tmp/d python3 eval/fresh.py OUT N SEED

OUT/NNk.wav (song NN, take k) + OUT/truth.json. One made-up song per NN, "recorded" three times.
Beat = quarter note; in 6/8 songs the beat is the dotted quarter (2 per bar).
common = [beat where the shared slow-down is strongest, extra seconds averaged over takes].
break.beat = score beat of the last note before the hold; restart.beat = score beat playing had reached.
A restart never lands on a passage that sounds the same as what was due next (nobody could hear that).
"""
import json, os, sys
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt, fftconvolve
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import render, tone, fold, SR

OPEN = [40, 45, 50, 55, 59, 64]
SH = {k: [None if c == 'x' else int(c) for c in v] for k, v in {
 'G': '320003', 'C': 'x32010', 'D': 'xx0232', 'Em': '022000', 'Am': 'x02210', 'E': '022100', 'A': 'x02220',
 'F': '133211', 'Bm': 'x24432', 'Dm': 'xx0231', 'G/B': 'x20003', 'D/F#': '200232', 'Cadd9': 'x32033',
 'Em7': '022033', 'Am7': 'x02010', 'Fmaj7': 'xx3210', 'A7': 'x02020', 'E7': '020100', 'B7': 'x21202',
 'F#m': '244222', 'Asus2': 'x02200', 'Dsus4': 'xx0233', 'E5': '022xxx', 'G5': '355xxx', 'A5': 'x022xx',
 'D5': 'xx023x', 'C5': 'x355xx', 'B5': 'x244xx'}.items()}
MAJ, MIN = [0, 2, 4, 5, 7, 9, 11], [0, 2, 3, 5, 7, 8, 10]
KEYS = {
 'G': (7, MAJ, ['G D/F# Em7 Cadd9', 'G Cadd9 G D', 'G Em7 Am7 D'], ['C D G Em', 'Em C G D'], ['Am C D D', 'Em Bm C D']),
 'C': (0, MAJ, ['C G/B Am Fmaj7', 'C Em Fmaj7 G', 'C Am Dm G'], ['F G C Am', 'Am F C G'], ['Dm Am F G', 'Am Em F G']),
 'D': (2, MAJ, ['D A Bm G', 'D Dsus4 G A', 'D D/F# G A'], ['G D A Bm', 'G A D D'], ['Em G A A', 'Bm F#m G A']),
 'Am': (9, MIN, ['Am G Fmaj7 E', 'Am C G D', 'Am Em Fmaj7 G'], ['F C G Am', 'C G Am F'], ['Dm Am E E7', 'F G Am Am7']),
 'A': (9, MAJ, ['A E F#m D', 'A Asus2 D E', 'A D A E7'], ['D E A F#m', 'D A E A'], ['Bm D E E7', 'F#m D Bm E']),
 'Em': (4, MIN, ['Em C G D', 'Em Am7 C B7', 'Em D C D'], ['C G D Em', 'G D Am C'], ['Am Em C B7', 'C D Em Em7'])}
FORMS = ['I4 V8 C8 V8 C8 O2', 'I4 V8 V8 C8 B4 C8 O2', 'V8 C8 V8 B4 C8 O2', 'I4 V8 C8 V8 C8 B8 C8 O4', 'I2 V8 C8 I2 V8 C8 O2',
         'I4 V8 C4 V8 C4 O2', 'V8 C8 B4 V8 O2', 'I4 V8 B4 V8 O4', 'I4 V8 C8 I4 V8 C8 B8 V8 C8 O4', 'V8 C4 B4 V4 O2', 'I4 V8 V8 C8 V8 C8 C8 O4']
STY = ['travis', 'strum', 'riff', 'ballad', 'waltz', 'six8']

# strum patterns: (position in quarter notes, stroke) D/U full, d/u light, x muted chk, b bass only
PAT = {'verse': ['0D 1x 1.5u 2.5u 3x 3.5u', '0b 1D 1.5u 2b 3D 3.5u', '0D 1d 1.5u 2.5u 3d', '0D 0.5x 1D 1.5u 2x 2.5u 3D 3.5x'],
       'chorus': ['0D 1D 1.5U 2.5U 3D 3.5U', '0D 0.5u 1D 1.5u 2D 2.5u 3D 3.5u', '0D 0.75u 1x 1.5U 1.75u 2.5U 3x 3.5U', '0D 1D 1.5U 2x 2.5U 3D 3.5U']}

def pat(s): return [(float(w[:-1]), w[-1]) for w in s.split()]

class Song:
    """Fixed composition; compose(habit) gives the score as one take's player plays it."""
    def __init__(s, seed, style):
        r = np.random.default_rng([seed, 11]); s.seed, s.style = seed, style
        s.capo = int(r.choice([0, 0, 0, 1, 2, 3, 4, 5]))
        s.bpb = {'waltz': 3, 'six8': 2}.get(style, 4)
        lo, hi = dict(travis=(84, 112), strum=(88, 126), riff=(92, 132), ballad=(60, 78), waltz=(92, 132), six8=(48, 64))[style]
        s.key = 'Em' if style == 'riff' else str(r.choice(list(KEYS)))
        if style == 'riff' and r.random() < .5: s.key = 'Am'
        for _ in range(4000):
            s.bpm = r.uniform(lo, hi); f = str(r.choice(FORMS)).split()
            m = 2 if style in ('waltz', 'six8') and r.random() < .5 else 1     # short bars: longer sections
            form = [(w[0], int(w[1:]) * m) for w in f]
            L = sum(n for _, n in form) * s.bpb * 60 / s.bpm
            if 64 < L < 91: break
        s.form = form
        s.swing = r.choice([0, 0, .05, .1]) if style in ('travis', 'strum') else 0
        _, _, V, C, B = KEYS[s.key]
        s.prog = {'V': str(r.choice(V)).split(), 'C': str(r.choice(C)).split(), 'B': str(r.choice(B)).split()}
        s.prog['I'] = s.prog['V']; s.prog['O'] = s.prog['V']
        s.kind = {'riff': 'guitar-electric' if r.random() < .7 else 'guitar-acoustic', 'ballad': 'guitar-nylon' if r.random() < .5 else 'guitar-acoustic',
                  'waltz': str(r.choice(['guitar-nylon', 'guitar-acoustic']))}.get(style, str(r.choice(['guitar-acoustic', 'guitar-acoustic', 'guitar-nylon', 'guitar-electric'])))
        T = dict(travis=dict(I='travis', V='travis', C=str(r.choice(['travis', 'strumC'])), B='arp'),
                 strum=dict(I=str(r.choice(['arp', 'strumV'])), V='strumV', C='strumC', B=str(r.choice(['arp', 'strumV']))),
                 riff=dict(I='riff', V=str(r.choice(['palm', 'riff'])), C='strumC', B='palm'),
                 ballad=dict(I='arp', V='arp', C=str(r.choice(['arpmel', 'strumV'])), B='slow'),
                 waltz=dict(I='waltz', V='waltz', C=str(r.choice(['waltz', 'arp3'])), B='arp3'),
                 six8=dict(I='arp6', V='arp6', C=str(r.choice(['strum6', 'arp6'])), B='slow'))[style]
        T['O'] = T['I']; s.tex = T
        s.pv, s.pc = str(r.choice(PAT['verse'])), str(r.choice(PAT['chorus']))
        s.finger = [int(x) for x in r.permutation([3, 4, 5, 4])]
        s.arp = [[0, 2, 3, 4, 5, 4, 3, 2], [0, 3, 4, 5, 3, 4, 5, 4], [0, 2, 4, 3, 5, 3, 4, 2]][r.integers(3)]
        s.nbars = sum(n for _, n in form); s.bars = []; s.sections = []
        bar = 0; count = {}
        for k, n in form:
            count[k] = count.get(k, 0) + 1; s.sections.append((bar * s.bpb, k))
            for i in range(n):
                ch = s.prog[k][(i // (2 if n == 16 else 1)) % 4]
                if n >= 8 and i == n - 1 and k == 'V': ch = {'Em': 'B7', 'Am': 'E7'}.get(s.key, ch)   # turnaround
                s.bars.append((k, count[k], i, n, ch))
            bar += n
        s.end = s.nbars * s.bpb                                              # the last chord lands here
        inner = [b for b, k in s.sections[1:-1] if 14 < b * 60 / s.bpm < (s.end * 60 / s.bpm - 14)]
        s.common = None
        if r.random() < .4 and inner:
            s.common = dict(end=int(r.choice(inner)), span=float(r.choice([3, 4, 5]) if s.bpb != 2 else r.choice([2, 3])), extra=float(r.uniform(.8, 2.5)))
        s.riffs = [s.make_riff(np.random.default_rng([seed, 12, i])) for i in range(2)]

    def pitch(s, st, fret): return OPEN[st] + fret + s.capo

    def make_riff(s, r):   # one-bar figure in minor pentatonic on the low strings
        base = {'Em': 0, 'Am': 5}.get(s.key, 0); penta = [0, 3, 5, 7, 10, 12]
        rh = [[0, .5, 1.5, 2, 2.5, 3.5], [0, .75, 1.5, 2, 3, 3.5], [0, .5, 1, 1.5, 2.5, 3, 3.5]][r.integers(3)]
        i = 0; out = []
        for x in rh:
            out.append((x, base + penta[i])); i = int(np.clip(i + r.choice([-2, -1, 1, 1, 2]), 0, 5))
        return out

    def fret_low(s, semi):  # semitones above low E -> string, pitch
        st = 0 if semi < 5 else 1 if semi < 10 else 2 if semi < 15 else 3
        return st, 40 + semi + s.capo

    def melody(s, k, i, rep, chord):
        r = np.random.default_rng([s.seed, 13, ord(k), i % 4 if i % 8 < 6 else i])
        root, scale, *_ = KEYS[s.key]; tones = {(OPEN[j] + f) % 12 for j, f in enumerate(SH[chord]) if f is not None}
        sc = [p for p in range(62, 77) if (p - root) % 12 in scale]
        if s.bpb == 4: rh = [[0, 1.5, 2, 3], [0, 1, 2.5], [0, 2, 2.5, 3], [0, 3]][r.integers(4)]
        elif s.bpb == 3: rh = [[0, 2], [0, 1, 2], [0, 1.5, 2], [0]][r.integers(4)]
        else: rh = [[0, 1], [0, 2/3, 1], [0, 1, 5/3]][r.integers(3)]
        p = int(r.choice([q for q in sc if q % 12 in tones])); out = []
        for x in rh:
            out.append((x, p)); j = sc.index(p) + int(r.choice([-2, -1, -1, 1, 1, 2])); p = sc[int(np.clip(j, 0, len(sc) - 1))]
        if rep > 1:                                                        # later verses: a small change
            q = np.random.default_rng([s.seed, 14, ord(k), i, rep])
            if q.random() < .3: m = q.integers(len(out)); out[m] = (out[m][0], sc[int(np.clip(sc.index(out[m][1]) + q.choice([-1, 1]), 0, len(sc) - 1))])
            elif q.random() < .2 and len(out) > 1: out.pop()
        return [(x, 5 if p >= 64 else 4, p + s.capo) for x, p in out]

    def compose(s, r):
        """Score notes [beat, end_beat, pitch, vel, string, tag, order, chord]; r decides this take's habits."""
        N = []
        def vary(p):
            p = pat(p)
            if r.random() < .4:                                            # this take's version of the pattern
                j = r.integers(1, len(p)); a, c = p[j]
                p[j] = (a, {'x': 'd', 'D': 'x', 'U': 'u', 'u': 'x', 'd': 'D', 'b': 'D'}[c])
            return p
        PV, PC = vary(s.pv), vary(s.pc)
        dyn = dict(I=.88, V=.9, C=1.12, B=.95, O=.85)
        for bi, (k, rep, i, n, ch) in enumerate(s.bars):
            b0 = bi * s.bpb; e = b0 + s.bpb; sh = SH[ch]; tex = s.tex[k]; g = dyn[k]
            low = [j for j in range(6) if sh[j] is not None]; root = low[0]
            alt = low[min(2, len(low) - 1)] if len(low) > 4 else low[1]
            nx = s.bars[bi + 1][4] if bi + 1 < s.nbars else s.bars[0][4]
            sw = lambda x: x + s.swing if abs(x % 1 - .5) < 1e-6 else x
            def add(x, st, v, tag, p=None, end=None, o=0):
                f = sh[st]
                if p is None:
                    if f is None: st = low[-1] if st > low[-1] else root; f = sh[st]
                    p = s.pitch(st, f)
                N.append([b0 + sw(x), e if end is None else b0 + end, p, v * g, st, tag, o, ch])
            def strum(x, c, end=None):
                if c == 'b': return add(x, root, 82, 'bass', end=end)
                acc = 10 if x in (1, 3) else 0
                st = low if c == 'D' else low[-4:] if c in 'd' else low[-4:][::-1] if c == 'U' else low[-3:][::-1] if c == 'u' else low
                v = {'D': 74, 'd': 58, 'U': 64, 'u': 50, 'x': 46}[c] + acc
                for o, q in enumerate(st): add(x, q, v - (4 * o if c in 'Uu' else 0), 'chk' if c == 'x' else 'str', end=x + .1 if c == 'x' else end, o=o)
            last4 = i % 4 == 3; closing = i == n - 1
            if s.style in ('ballad', 'six8', 'waltz') and closing and k in 'VBC' and (s.seed + bi) % 3:
                # written long chord, or chord then a rest
                rest = (s.seed + bi) % 3 == 1; h = s.bpb / 2 if s.bpb != 3 else 2
                for o, q in enumerate(low): add(0, q, 70, 'roll', end=h if rest else None, o=o)
                continue
            if tex == 'travis':
                for x, st, v in [(0, root, 80), (1, alt, 66), (2, low[1] if len(low) > 4 else root, 76), (3, alt, 66)]: add(x, st, v, 'bass')
                mel = s.melody(k, i, rep, ch); used = [x for x, *_ in mel]
                for x, st, p in mel: add(x, st, 84, 'mel', p=p)
                for x, st in zip((.5, 1.5, 2.5, 3.5), s.finger):
                    if x not in used and not (x == .5 and i % 2): add(x, st, 58, 'arp')
            elif tex in ('strumV', 'strumC'):
                P = PV if tex == 'strumV' else PC
                if s.style == 'ballad': P = pat('0D 2d 2.5u 3d')
                for x, c in P:
                    if last4 and tex == 'strumV' and x >= 3: continue
                    strum(x, c)
                if last4 and tex == 'strumV': s.run(add, root, sh, nx, 3)
            elif tex == 'riff':
                rf = s.riffs[i % 4 == 3]; sh2 = {'Em': {'Am': 5, 'Am7': 5, 'C': 8, 'G': 3, 'D': 10, 'B7': 7}, 'Am': {}}[s.key].get(ch, 0) if i % 4 in (2,) else 0
                for j, (x, m) in enumerate(rf):
                    st, p = s.fret_low(min(m + sh2, 24)); add(x, st, 88 if x in (0, 2) else 74, 'riff', p=p, end=rf[j + 1][0] if j + 1 < len(rf) else None)
            elif tex == 'palm':
                fr = sh[root]; hi = low[:3]
                for x in np.arange(0, 4, .5):
                    if last4 and x >= 2: break
                    if x in (1.5, 3.5) and i % 2:
                        for o, q in enumerate(hi): add(x, q, 82, 'str', o=o, end=x + .5)
                    else: add(x, root, 80 if x % 2 == 0 else 66, 'palm', end=x + .3)
                if last4: s.run(add, root, sh, nx, 2)
            elif tex in ('arp', 'arpmel'):
                L = [root] + low[-5:]
                for j, q in enumerate(s.arp):
                    if s.style == 'ballad' and i % 4 == 1 and j > 5: continue
                    st = root if j == 0 else q; add(j / 2, st, 76 if j == 0 else 58, 'bass' if j == 0 else 'arp')
                if tex == 'arpmel' or k == 'V':
                    for x, st, p in s.melody(k, i, rep, ch): add(x, st, 86, 'mel', p=p)
            elif tex == 'waltz':
                add(0, root if i % 2 == 0 else alt, 84, 'bass')
                for x in (1, 2):
                    for o, q in enumerate(low[-3:]): add(x, q, 54, 'str', o=o, end=x + .8 if x == 2 else None)
                for x, st, p in s.melody(k, i, rep, ch): add(x, st, 86, 'mel', p=p)
            elif tex == 'arp3':
                for j, q in enumerate([root, 3, 4, 5, 4, 3]): add(j / 2, q, 78 if j == 0 else 60, 'bass' if j == 0 else 'arp')
            elif tex == 'arp6':
                for j, q in enumerate([root, 3, 4, 5, 4, 3]): add(j / 3, q, 78 if j == 0 else 66 if j == 3 else 56, 'bass' if j == 0 else 'arp')
                if k in 'VC':
                    for x, st, p in s.melody(k, i, rep, ch): add(x, st, 84, 'mel', p=p)
            elif tex == 'strum6':
                for x, c in [(0, 'D'), (2/3, 'u'), (1, 'D'), (4/3, 'x' if i % 2 else 'd'), (5/3, 'u')]: strum(x, c)
            elif tex == 'slow':
                for o, q in enumerate(low): add(0, q, 68, 'roll', o=o)
                for x, st, p in s.melody(k, i, rep, ch)[1:]: add(x, st, 78, 'mel', p=p)
        ch = {'Am': 'Am', 'Em': 'Em'}.get(s.key, s.key); sh = SH[ch]
        for o, q in enumerate(j for j in range(6) if sh[j] is not None): N.append([s.end, s.end + 8, s.pitch(q, sh[q]), 70, q, 'roll', o, ch])
        # one string sounds one note: keep the melody where a pick pattern wants the same string
        best = {}
        for n in N:
            key = (round(n[0], 3), n[4]); pr = {'mel': 3, 'bass': 2}.get(n[5], 1)
            if key not in best or pr > best[key][0]: best[key] = (pr, n)
        return sorted((n for _, n in best.values()), key=lambda n: (n[0], n[6]))

    def run(s, add, root, sh, nx, x0):   # walking bass into the next chord
        _, scale, *_ = KEYS[s.key]; key = KEYS[s.key][0]
        nl = next(j for j in range(6) if SH[nx][j] is not None); a = OPEN[root] + sh[root]; z = OPEN[nl] + SH[nx][nl]
        sc = [p for p in range(40, 60) if (p - key) % 12 in scale]; m = int((4 - x0) * 2)
        d = 1 if z >= a else -1
        below = [p for p in sc if (p < z if d > 0 else p > z)]
        w = (below[-m:] if d > 0 else below[:m][::-1]) or [a]
        for j in range(m):
            p = w[min(j, len(w) - 1)]; st = max(q for q in range(4) if OPEN[q] <= p)
            add(x0 + j / 2, st, 76, 'riff', p=p + s.capo, end=x0 + j / 2 + .5)

def tempo(song, r, factor, extra):
    """beat -> clean time for one take."""
    g = np.arange(0, song.end + 12, 1 / 12); d = np.full(len(g), 60 / song.bpm * factor)
    k = max(4, int(len(g) / (12 * 10))); w = np.interp(g, np.linspace(0, g[-1], k), np.cumsum(r.normal(0, .012, k)))
    d *= np.exp(np.clip(w - w.mean(), -.05, .05))
    sec = np.array([b for b, _ in song.sections]); idx = np.searchsorted(sec, g, side='right') - 1
    fac = {'C': 1 - r.uniform(0, .05), 'B': 1 + r.uniform(-.01, .02), 'I': 1, 'V': 1, 'O': 1.03}
    f = np.array([fac[song.sections[i][1]] for i in idx]); f = np.convolve(np.pad(f, 24, 'edge'), np.ones(49) / 49, 'valid'); d *= f
    for b in sec[1:]:                                                    # small breath at section ends
        d *= 1 + r.uniform(0, .06) * np.exp(-((g - b + .7) / .6) ** 2)
    for _ in range(r.integers(1, 5)):                                    # hesitations too small to be events
        i = r.integers(48, len(g) - 160); d[i:i + 6] += r.uniform(.03, .14) * 2
    fin = song.end; d *= 1 + .18 * np.clip((g - fin + 3) / 3, 0, 1)      # usual slowing into the last chord
    if song.common:
        c = song.common; a = c['end'] - c['span']; x = (g - a) / c['span']; m = (x >= 0) & (x < 1)
        h = np.where(m, np.sin(np.pi * np.clip(x, 0, 1)) ** 2, 0); d += h * extra / (h.sum() / 12)
    t = np.concatenate([[0], np.cumsum(d[:-1]) / 12])
    return lambda b: np.interp(b, g, t)

def similar(score, a, b, span):
    A = {(round(n[0] - a, 1), n[2]) for n in score if a - 1e-6 <= n[0] < a + span}
    B = {(round(n[0] - b, 1), n[2]) for n in score if b - 1e-6 <= n[0] < b + span}
    return len(A & B) / max(1, len(A | B))

def place(song, score, T, r, K):
    """Pick events. Each: kind, bl (last beat struck), bn (next due), + parameters."""
    cl = np.array(sorted({round(n[0], 4) for n in score})); ct = T(cl); tend = T(song.end)
    tags = {}
    for n in score: tags.setdefault(round(n[0], 4), set()).add(n[5])
    ends = {}
    for n in score: ends[round(n[0], 4)] = max(ends.get(round(n[0], 4), 0), n[1])
    cp = T(song.common['end'] - song.common['span'] / 2) if song.common else -99
    while K:
        kinds = [str(x) for x in r.choice(['break', 'restart'], K)]           # fixed first, so hard-to-place restarts stay common
        for _ in range(1500):
            u = np.sort(r.uniform(4.5, tend + 4 * kinds.count('restart') - 4.5, K)); adv = np.diff(np.concatenate([[0], u]))
            pos, first, out, ok = 0., True, [], True
            for kd, a in zip(kinds, adv):
                a = a if first else max(a, 0); tgt = pos + a; j = int(np.argmin(np.abs(ct - tgt)))
                if kd == 'break' and r.random() < .6:                    # most often before a chord change
                    b = round(cl[j] / song.bpb) * song.bpb; j = int(np.argmin(np.abs(cl - b)))
                if j < 1 or j >= len(cl) - 1: ok = False; break
                bl, bn = cl[j - 1], cl[j]; tl, tn = ct[j - 1], ct[j]
                if tl - pos < (4.3 if first else 6.4) or tend - tl < 4.6 or abs(tl - cp) < 7: ok = False; break
                wrong = r.random() < .35
                if kd == 'break':
                    dead = tags[bl] <= {'chk', 'palm'} or ends[bl] < bn - .3
                    ring = r.random() < .6 and not dead
                    ln = float(np.exp(r.uniform(np.log(.6), np.log(4.0))))
                    if tn - tl > .9: ln = max(ln, min(4., 1.2 * (tn - tl)))
                    if ring:                                             # only as long as the sampled string really sounds
                        room = max(len(tone(song.kind, fold(n[2]))) / SR for n in score if round(n[0], 4) == bl and n[1] >= bn - .3) * .95 - (tn - tl)
                        if room < .6: ring = False
                        else: ln = min(ln, room)
                    out.append(dict(kind=kd, bl=bl, bn=bn, len=ln, ringing=bool(ring), wrong=wrong)); pos = tn
                else:
                    if tn - tl > .75: ok = False; break
                    back = float(np.exp(r.uniform(0, np.log(8 * song.bpb)))); bb = bn - back
                    if back > song.bpb * .8 and r.random() < .75: bb = round(bb / song.bpb) * song.bpb
                    i = int(np.argmin(np.abs(cl - bb))); bb = cl[i]
                    if bb < 0 or not 1 - 1e-6 <= bn - bb <= 8 * song.bpb + 1e-6 or abs(ct[i] - cp) < 4: ok = False; break
                    if similar(score, bb, bn, song.bpb) > .5: ok = False; break
                    p = 0. if r.random() < .15 else float(r.uniform(.05, 2.))
                    out.append(dict(kind=kd, bl=bl, bn=bn, bb=bb, pause=p, slow=float(r.uniform(.1, .3)) if r.random() < .4 else 0., wrong=wrong, letring=r.random() < .4)); pos = ct[i]
                first = False
            if ok: return out
        K -= 1
    return []

def perform(song, r, extra, factor):
    """One take -> notes, truth, noises. All times in seconds from song start; caller adds the lead-in."""
    score = song.compose(r); T = tempo(song, r, factor, extra)
    ev = place(song, score, T, r, int(r.choice(4, p=[.15, .32, .32, .21])))
    segs = []; f = lambda b: T(b); b0 = 0.
    for e in ev:
        segs.append((b0, e['bn'], f, e))
        if e['kind'] == 'break': f = (lambda g, d: lambda b: g(b) + d)(f, e['len']); b0 = e['bn']
        else:
            e['at'] = float(f(e['bn'])); base = e['at'] + e['pause']; s, tb = e['slow'], T(e['bb'])
            f = (lambda base, s, tb: lambda b: base + (T(b) - tb) + s * 1.5 * (1 - np.exp(-(T(b) - tb) / 1.5)))(base, s, tb); b0 = e['bb']
    segs.append((b0, song.end + 1, f, None))
    keep = {round(b, 4) for e in ev for b in (e['bl'], e['bn'], e.get('bb', e['bn']))} | {0., float(song.end)}
    P = []; noises = []; events = []; jit = r.uniform(.006, .013); carry = []; marks = {}; spread = r.uniform(.006, .014)
    for si, (a, z, f, e) in enumerate(segs):
        for b in range(int(np.ceil(a - 1e-6)), int(min(np.ceil(z - 1e-6), song.end + 1))): marks[b] = float(f(b))
        groups = {}
        for n in score:
            if a - 1e-4 <= n[0] < z - 1e-4: groups.setdefault(round(n[0], 4), []).append(n)
        prevch = None; mine = []; floor = segs[si - 1][3]['at'] + segs[si - 1][3]['pause'] if si and segs[si - 1][3]['kind'] == 'restart' else -9
        gb = sorted(groups)
        for gi, b in enumerate(gb):
            g = groups[b]; prot = b in keep; tag = {n[5] for n in g}; lastg = e is not None and gi == len(gb) - 1
            if not prot:
                q = r.random()
                if tag <= {'chk'} and q < .12 or tag <= {'str'} and b % 1 and q < .07 or tag <= {'arp'} and q < .03 or tag <= {'bass'} and q < .05: continue
                if len(g) > 1 and r.random() < .04: g = [n for n in g if n[5] != 'bass'] or g
                if tag <= {'mel', 'riff', 'arp'} and r.random() < .012: continue
            t0 = float(f(b)) + float(np.clip(r.normal(0, jit), -.028, .028)); t0 = max(t0, floor) if gi == 0 else t0
            bad = r.random() < .012 or (lastg and e['wrong']); wrongs = set(r.choice(len(g), min(len(g), 1 + (len(g) > 3)), replace=False)) if bad else set()
            sp = spread * (4 if 'roll' in tag else 1.4 if 'str' in tag and song.style == 'ballad' else 1) * r.uniform(.7, 1.2); acc = r.normal(1, .06)
            for i, n in enumerate(g):
                p, v = n[2], n[3] * acc * r.normal(1, .05)
                if i in wrongs: p += int(r.choice([-2, -1, 1, 2])); v *= r.uniform(.85, 1.1)
                on = t0 + n[6] * sp + (abs(r.normal(0, .005)) if n[6] == 0 and len(g) > 1 and n[5] != 'str' else 0)
                endb = n[1]; hold = e and e['kind'] == 'break' and e['ringing'] and endb >= z - .3
                if n[5] == 'chk': off = on + r.uniform(.035, .06)
                elif n[5] == 'palm': off = on + r.uniform(.11, .17)
                else:
                    off = float(f(min(endb, song.end + 8))) + r.uniform(-.02, .03)
                    if hold: off = float(f(z)) + e['len'] + r.uniform(-.03, .02)
                    elif e and e['kind'] == 'break' and not e['ringing'] and endb > b + .2 and off > f(e['bl']) : off = min(off, float(f(e['bl'])) + e.setdefault('damp', r.uniform(.12, .4)) + n[6] * sp)
                    elif e and e['kind'] == 'restart' and off > e['at'] - .05: off = e['at'] + (e['pause'] + .02 if e['letring'] else e.setdefault('damp', r.uniform(.02, .15)))
                mine.append([on, max(off, on + .03), p, float(np.clip(v, 18, 118)), n[4], b, n[5]])
            if 'chk' in tag: noises.append(('chk', t0, r.uniform(.05, .12)))
            if prevch and g[0][7] != prevch and r.random() < .22 and not lastg: noises.append(('squeak', t0 - r.uniform(.03, .12), r.uniform(.006, .025)))
            prevch = g[0][7]
            # habits between the written notes: an extra light upstroke, a brushed string
            if gi + 1 < len(gb) and not lastg:
                gap = gb[gi + 1] - b
                if tag <= {'str'} and gap >= .9 and r.random() < .10:
                    for o, n in enumerate(sorted(g, key=lambda n: -n[4])[:3]): x = float(f(b + gap / 2)) + o * sp; mine.append([x, float(f(gb[gi + 1])), n[2], n[3] * .6, n[4], None, 'extra'])
                elif r.random() < .025:
                    st = int(r.integers(6)); x = float(f(b + gap * r.uniform(.3, .7))); mine.append([x, x + r.uniform(.05, .4), OPEN[st] + song.capo, r.uniform(18, 34), st, None, 'touch'])
        P += mine
        if e:
            bl = [n[0] for n in mine if n[5] == round(e['bl'], 4)]
            if e['kind'] == 'break':
                events.append(dict(kind='break', at=max(bl), len=e['len'], ringing=e['ringing'], beat=float(e['bl']), _gap=float(f(e['bn']) - f(e['bl'])), _bn=round(e['bn'], 4)))
            else:
                events.append(dict(kind='restart', at=e['at'], resume=None, pause=None, back=float(T(e['bn']) - T(e['bb'])), beat=float(e['bn']), _seg=si + 1))
        if si and segs[si - 1][3]['kind'] == 'restart':
            q = next(x for x in events if x.get('_seg') == si); q['resume'] = min(n[0] for n in mine); q['pause'] = q['resume'] - q['at']
    P.sort(key=lambda n: n[0])
    nxt = {}
    for n in reversed(P):                                                 # a string struck again stops its old note
        if n[4] in nxt: n[1] = min(n[1], max(nxt[n[4]], n[0] + .012))
        nxt[n[4]] = n[0]
    return P, events, sorted(marks.items()), noises, float(f(song.end))

def check(P, events, marks, song):
    """Compare the truth with the final note list; returns a list of problems."""
    bad = []; on = np.array(sorted(n[0] for n in P)); song_on = [n for n in P if n[6] != 'test']; t0 = min(n[0] for n in song_on); tl = max(marks, key=lambda m: m[0])[1]
    stop = -1e9
    for e in events:
        x = e['at']
        if x - t0 < 4 or tl - x < 4: bad.append('edge')
        if x - stop < 6: bad.append('spacing')
        if e['kind'] == 'restart':
            stop = e['resume']
            if ((on >= x - 1e-6) & (on < e['resume'] - 1e-6)).any(): bad.append('note in pause')
            if x - on[on < x].max() > .9: bad.append('stop far from last note')
            if not (np.abs(on - e['resume']) < 1e-6).any(): bad.append('resume without note')
            if not -1e-6 <= e['pause'] <= 2.1: bad.append('pause size')
            A = [(n[5], n[2]) for n in song_on if n[5] is not None and x - e['back'] - .3 < n[0] < x]
            B = {(n[5], n[2]) for n in song_on if n[5] is not None and e['resume'] - 1e-6 <= n[0] < e['resume'] + e['back'] * 1.5 + .6}
            A = [k for k in A if k[0] >= min(b for b, _ in B)]
            if not A or np.mean([k in B for k in A]) < .6: bad.append('replay differs')
        else:
            nx = on[on > x + 1e-6].min(); stop = nx
            if not (np.abs(on - x) < 1e-6).any(): bad.append('hold without note')
            if abs(nx - x - e['_gap'] - e['len']) > .1: bad.append(f"hold gap {nx - x - e['_gap'] - e['len']:.3f}")
            if e['ringing'] != any(n[0] <= x + 1e-6 and n[1] > nx - .1 and nx - .1 > n[0] for n in P): bad.append('ringing')
    k = [b for b, _ in marks]; t = np.array([m for _, m in marks])
    if k != list(range(song.end + 1)) or (np.diff(t) <= 0).any(): bad.append('marks order')
    last = {}
    for n in song_on:
        if n[5] is not None: last.setdefault(n[5], []).append(n[0])
    for b, m in marks:
        if float(b) in last and min(abs(q - m) for q in last[float(b)]) > .05: bad.append(f'mark {b}')
    return bad

def burst(kind, r):
    if kind == 'chk':
        n = int(.05 * SR); x = r.standard_normal(n) * np.exp(-np.arange(n) / (.011 * SR)); return sosfilt(butter(2, [500, 5000], 'band', fs=SR, output='sos'), x)
    if kind == 'squeak':
        n = int(r.uniform(.06, .16) * SR); fr = np.linspace(*r.uniform(1400, 3200, 2), n); x = np.sin(2 * np.pi * np.cumsum(fr) / SR) * .5 + r.standard_normal(n); x *= np.hanning(n)
        return sosfilt(butter(2, [1200, 5500], 'band', fs=SR, output='sos'), x)
    if kind == 'talk':
        out = []; f0 = r.uniform(95, 210)
        for _ in range(r.integers(1, 7)):
            n = int(r.uniform(.09, .26) * SR); f = f0 * np.linspace(r.uniform(.9, 1.2), r.uniform(.8, 1.05), n)
            src = np.diff(np.floor(np.cumsum(f) / SR), prepend=0) + .02 * r.standard_normal(n); y = 0
            for lo, hi, a in ((280, 800, 1), (900, 2200, .6), (2300, 3200, .25)):
                c = r.uniform(lo, hi); y = y + a * sosfilt(butter(1, [c * .9, c * 1.1], 'band', fs=SR, output='sos'), src)
            out += [y * np.hanning(n) ** .5, np.zeros(int(r.uniform(.01, .09) * SR))]
        return np.concatenate(out)
    n = int(r.uniform(.3, .9) * SR); x = np.zeros(n); i = 0; per = r.uniform(.008, .03)   # chair creak: stick-slip clicks
    while i < n: x[i] = r.uniform(.4, 1); i += int(per * r.uniform(.7, 1.3) * SR)
    c = r.uniform(350, 1100); return sosfilt(butter(2, [c * .8, c * 1.3], 'band', fs=SR, output='sos'), x) * np.hanning(n)

def record(P, noises, end, kind, r, room, snr, events, drive):
    """Notes -> audio through a guitar, a room and a cheap microphone."""
    cents = r.uniform(-14, 14); q = 2 ** (cents / 1200)                    # tuning, without moving the times
    y = render([[a * q, b * q, p, v, b * q] for a, b, p, v, *_ in P], kind=kind, ring=0, room=room, snr=90, seed=int(r.integers(1e9)), tail=float(r.uniform(.3, 1.5)))
    y = np.interp(np.arange(int(len(y) / q)) * q, np.arange(len(y)), y)
    if drive: y = np.tanh(drive * y) / np.tanh(drive)
    lvl = np.sqrt(np.mean(y ** 2)); z = np.zeros(len(y))
    def put(k, t, g):
        x = burst(k, r); x = x / (np.sqrt(np.mean(x ** 2)) + 1e-9) * g; i = max(0, int(t * SR)); x = x[:max(0, len(z) - i)]; z[i:i + len(x)] += x
    for k, t, g in noises: put(k, t, g * 6 * lvl)
    for _ in range(r.choice(3, p=[.5, .35, .15])): put(str(r.choice(['talk', 'creak'])), r.uniform(0, end), r.uniform(.12, .45) * lvl)
    for e in events:
        if e['kind'] == 'restart' and e['pause'] > .5 and r.random() < .3: put('talk', e['at'] + .1, r.uniform(.2, .6) * lvl)
    n = int(.12 * SR); ir = r.standard_normal(n) * np.exp(-np.arange(n) / (.03 * SR)) * .03; ir[0] = 1; y = y + fftconvolve(z, ir)[:len(z)]
    y *= 10 ** (np.interp(np.arange(len(y)), np.linspace(0, len(y), 6), np.cumsum(r.normal(0, .5, 6))) / 20)
    F = np.fft.rfft(r.standard_normal(len(y))); F /= np.maximum(np.arange(len(F)), 40) ** r.uniform(.2, .6)
    nz = np.fft.irfft(F, len(y)); nz *= np.sqrt(np.mean(y ** 2)) / nz.std() * 10 ** (-snr / 20)
    if r.random() < .3: nz += .3 * nz.std() * np.sin(2 * np.pi * 60 * np.arange(len(y)) / SR)
    y = y + nz
    if r.random() < .55: y = sosfilt(butter(2, [r.uniform(110, 260), r.uniform(3400, 7500)], 'band', fs=SR, output='sos'), y)
    else: y = sosfilt(butter(1, 50, 'high', fs=SR, output='sos'), y)
    return (r.uniform(.12, .9) * y / np.abs(y).max()).astype(np.float32)

def main(out, N, seed):
    os.makedirs(out, exist_ok=True); truth = []; fixed = 0; R = np.random.default_rng([seed, 1])
    order = [str(x) for _ in range(N // 6 + 1) for x in R.permutation(STY)][:N]; counts = {'break': 0, 'break ringing': 0, 'restart': 0}
    for i, style in enumerate(order):
        song = Song(seed * 1000 + i, style); r = np.random.default_rng([seed, 2, i]); room, snr = r.uniform(.05, .35), r.uniform(17, 33)
        base = r.uniform(-1, 1, 3); base = (base - base.mean()) / (np.ptp(base) + 1e-9) * r.uniform(.03, .12)
        ex = r.normal(1, .06, 3); ex /= ex.mean(); takes = []; drive = r.uniform(1, 4) if song.kind == 'guitar-electric' else 0
        for k in range(3):
            for a in range(60):                                          # redo a take whose truth does not fit its notes
                q = np.random.default_rng([seed, 3, i, k, a])
                P, ev, marks, noises, end = perform(song, q, song.common['extra'] * ex[k] if song.common else 0, 1 + base[k])
                lead = q.uniform(.15, 3.5); pre = []
                if q.random() < .35:                                     # test strums, then the song
                    t = lead; ch = SH[song.bars[0][4]]; m = q.integers(1, 5)
                    for _ in range(m):
                        st = [j for j in range(6) if ch[j] is not None]; st = st if q.random() < .6 else [int(q.choice(st))]
                        d = q.uniform(.35, 1.1); v = q.uniform(40, 75)
                        pre += [[t + o * .012, t + d, song.pitch(j, ch[j]), v, j, None, 'test'] for o, j in enumerate(st)]; t += d
                    lead = t + q.uniform(.7, 2.5)
                lead += max(0, .05 - min(n[0] for n in P))
                P = pre + [[n[0] + lead, n[1] + lead, *n[2:]] for n in P]; marks = [(b, t + lead) for b, t in marks]; noises = [(c, t + lead, g) for c, t, g in noises]
                for e in ev:
                    for key in ('at', 'resume'):
                        if key in e: e[key] += lead
                bad = check(P, ev, marks, song)
                if not bad: break
                fixed += 1; print(f'  {i:02d}{k} redo: {sorted(set(bad))}')
            else: raise SystemExit(f'{i:02d}{k}: no valid take')
            y = record(P, noises, end + lead, song.kind, q, room * q.uniform(.8, 1.2), float(np.clip(snr + q.uniform(-4, 4), 15, 35)), ev, drive)
            sf.write(f'{out}/{i:02d}{k}.wav', y, SR)
            for e in ev: counts[e['kind']] += 1; counts['break ringing'] += e.get('ringing', False)
            takes.append(dict(events=[{a: (round(v, 4) if isinstance(v, float) else v) for a, v in e.items() if a[0] != '_'} for e in ev],
                              marks=[[b, round(t, 4)] for b, t in marks], dur=round(len(y) / SR, 3)))
        c = song.common
        truth.append(dict(id=f'{i:02d}', piece=f"{style} {song.key} capo{song.capo} {song.bpm:.0f}bpm {song.bpb}/bar {song.kind[7:]} " + ''.join(f'{a}{n}' for a, n in song.form),
                          common=[round(c['end'] - c['span'] / 2, 2), round(c['extra'], 3)] if c else None, takes=takes))
        print(truth[-1]['id'], truth[-1]['piece'], truth[-1]['common'], [len(t['events']) for t in takes], [t['dur'] for t in takes])
    json.dump(truth, open(f'{out}/truth.json', 'w'))
    print(f'{out}: {counts}, common {sum(t["common"] is not None for t in truth)}/{N}; self-check: all takes pass ({fixed} redone)')

if __name__ == '__main__': main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
