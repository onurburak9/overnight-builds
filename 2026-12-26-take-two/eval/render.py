"""Test takes with known truth: note lists -> sampled guitar audio.

Human timing: MIDI performances and beat marks from the ASAP dataset (CC BY-NC-SA, not shipped).
Guitar sounds: tonejs-instruments samples (CC BY 3.0, not shipped).
A take is a list of notes [on, off, pitch, vel] plus marks: song position (beat) <-> time.
"""
import glob, os, re, numpy as np, soundfile as sf, mido
from scipy.signal import resample_poly, fftconvolve
SR = 22050
D = os.environ.get('TT_DATA', '/tmp/d')
NAMES = {'C':0,'Cs':1,'D':2,'Ds':3,'E':4,'F':5,'Fs':6,'G':7,'Gs':8,'A':9,'As':10,'B':11}
_bank = {}

def bank(kind):
    if kind not in _bank:
        b = {}
        for f in glob.glob(f'{D}/ti/samples/{kind}/*.wav'):
            m = re.match(r'([A-G]s?)(\d)', os.path.basename(f))
            x, sr = sf.read(f)
            if x.ndim > 1: x = x.mean(1)
            x = resample_poly(x, 1, sr // SR)
            i = np.argmax(np.abs(x) > 0.05 * np.abs(x).max())   # start at the pluck
            x = x[max(0, i - 40):]
            b[NAMES[m[1]] + 12 * (int(m[2]) + 1)] = x / (np.abs(x).max() + 1e-9)
        _bank[kind] = b
    return _bank[kind]

def tone(kind, p, cache={}):
    k = (kind, p)
    if k not in cache:
        b = bank(kind); q = min(b, key=lambda a: abs(a - p)); x = b[q]
        r = 2 ** ((p - q) / 12)
        n = int(len(x) / r)
        cache[k] = np.interp(np.arange(n) * r, np.arange(len(x)), x) if r != 1 else x
    return cache[k]

def load_midi(path):
    t, on, out = 0, {}, []
    for m in mido.MidiFile(path):
        t += m.time
        if m.type == 'note_on' and m.velocity: on.setdefault(m.note, []).append((t, m.velocity))
        elif m.type in ('note_off', 'note_on') and on.get(m.note):
            a, v = on[m.note].pop(0); out.append([a, t, m.note, v])
    out.sort()
    return out

def beats(path):
    return np.array([float(l.split('\t')[0]) for l in open(path) if l.strip()])

def fold(p):
    while p < 40: p += 12
    while p > 80: p -= 12
    return p

def render(notes, kind='guitar-acoustic', ring=1.2, room=0.2, snr=35, noise='pink', seed=0, detune=0.0, tail=2.0):
    rng = np.random.default_rng(seed)
    end = max(n[1] for n in notes) + ring + tail
    y = np.zeros(int(end * SR) + SR)
    last = {}
    for a, b, p, v, *rest in sorted(notes):
        p = fold(p); damp = rest[0] if rest else None
        stop = b + ring if damp is None else min(b + ring, damp)
        x = tone(kind, p)
        n = min(len(x), int((stop - a) * SR))
        if n < 200: continue
        s = x[:n] * (v / 100) ** 1.5
        f = min(n, int(0.06 * SR)); s = s.copy(); s[-f:] *= np.linspace(1, 0, f)
        i = int(a * SR); s = s[:len(y) - i]; y[i:i + len(s)] += s
    if detune: # whole take slightly sharp or flat, in semitones (changes speed by the same tiny factor: undone by caller marks)
        pass
    if room:
        n = int(room * SR * 3); ir = rng.standard_normal(n) * np.exp(-6.9 * np.arange(n) / (room * SR * 3)); ir[0] = 0
        w = fftconvolve(y, ir)[:len(y)]
        y = y + 0.35 * w * (np.std(y) / (np.std(w) + 1e-9))
    y /= np.abs(y).max() + 1e-9
    n = rng.standard_normal(len(y))
    if noise == 'pink':
        F = np.fft.rfft(n); F /= np.sqrt(np.maximum(np.arange(len(F)), 1)); n = np.fft.irfft(F, len(y))
    act = np.sqrt(np.mean(y ** 2)); n *= act / (np.std(n) * 10 ** (snr / 20))
    y = y + n
    return (0.7 * y / np.abs(y).max()).astype(np.float32)

# --- edits, all on note lists; marks = [(beat, time)] move along ---
def shift(notes, t, d):  # everything from t on moves by d
    return [[a + d, b + d, *r] if a >= t - 1e-6 else [a, b, *r] for a, b, *r in notes]

def add_break(notes, marks, t, d, ringing=True):
    """Hold for d extra seconds before the first note at or after t."""
    out = []
    for a, b, p, v, *r in notes:
        if a >= t - 1e-6: out.append([a + d, b + d, p, v, *r])
        elif ringing and b > t - 0.15: out.append([a, b + d, p, v, *r])
        elif not ringing: out.append([a, min(b, t), p, v, t + 0.05])
        else: out.append([a, b, p, v, *r])
    return out, [(k, m + d if m >= t - 1e-6 else m) for k, m in marks]

def add_restart(notes, marks, t, back, pause=0.4):
    """Play up to t, stop, go back `back` seconds and carry on from there."""
    first = [[a, min(b, t), p, v, t + 0.1] for a, b, p, v, *r in notes if a < t - 1e-6]
    s = t - back; d = back + pause
    again = [[a + d, b + d, p, v, *r] for a, b, p, v, *r in notes if a >= s - 1e-6]
    m = [(k, x) for k, x in marks if x < t] + [(k, x + d) for k, x in marks if x >= s]
    return first + again, m

def stretch(notes, marks, f):
    """f: time -> new time, increasing."""
    return [[f(a), f(b), *r] for a, b, *r in notes], [(k, f(m)) for k, m in marks]
