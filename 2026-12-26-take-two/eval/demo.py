"""The made-up takes the page opens with: a plain fingerpicked setting of Greensleeves
(traditional, 16th century), arranged here. Writes demo/takeN.mp3 and demo/truth.json."""
import os, sys, json, random, subprocess, numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import *
from takes import humanise
N = dict(E3=52, G3=55, Gs3=56, A3=57, B3=59, C4=60, D4=62, E4=64, Fs4=66, G4=67, Gs4=68, A4=69, B4=71, C5=72, D5=74, E5=76, Fs5=78, G5=79)
# melody per bar of six eighths: (note, start, length)
V = ['C5 0 2,D5 2 1,E5 3 1.5,Fs5 4.5 .5,E5 5 1', 'D5 0 2,B4 2 1,G4 3 1.5,A4 4.5 .5,B4 5 1', 'C5 0 2,A4 2 1,A4 3 1.5,Gs4 4.5 .5,A4 5 1', 'B4 0 2,Gs4 2 1,E4 3 2,A4 5 1',
     'C5 0 2,D5 2 1,E5 3 1.5,Fs5 4.5 .5,E5 5 1', 'D5 0 2,B4 2 1,G4 3 1.5,A4 4.5 .5,B4 5 1', 'C5 0 1.5,B4 1.5 .5,A4 2 1,Gs4 3 1.5,Fs4 4.5 .5,Gs4 5 1', 'A4 0 3,A4 3 3']
W = ['G5 0 3,G5 3 1.5,Fs5 4.5 .5,E5 5 1', 'D5 0 2,B4 2 1,G4 3 1.5,A4 4.5 .5,B4 5 1', 'C5 0 2,A4 2 1,A4 3 1.5,Gs4 4.5 .5,A4 5 1', 'B4 0 2,Gs4 2 1,E4 3 3',
     'G5 0 3,G5 3 1.5,Fs5 4.5 .5,E5 5 1', 'D5 0 2,B4 2 1,G4 3 1.5,A4 4.5 .5,B4 5 1', 'C5 0 1.5,B4 1.5 .5,A4 2 1,Gs4 3 1.5,Fs4 4.5 .5,Gs4 5 1', 'A4 0 3,A4 3 3']
AM, G, E, C = [45, 52, 57], [43, 50, 55], [40, 47, 52], [48, 52, 55]
CV, CW = [AM, G, AM, E, AM, G, E, AM], [C, G, AM, E, C, G, E, AM]
S = .29
def piece():
    n, m, bar = [], [], 0
    for mel, ch in ((V, CV), (V, CV), (W, CW), (W, CW)):
        for i in range(8):
            t = 1 + bar * 6 * S; m.append((bar, t))
            for x in mel[i].split(','):
                p, s, l = x.split(); n.append([t + float(s) * S, t + (float(s) + float(l)) * S, N[p], 92])
            for k, p in ((0, ch[i][0]), (1, ch[i][1]), (2, ch[i][2]), (3, ch[i][0]), (4, ch[i][1])): n.append([t + k * S, t + (k + 1.6) * S, p, 62 if k else 74])
            bar += 1
    n.sort(); return n, m, bar
if __name__ == '__main__':
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); base, marks, bars = piece(); T = dict(marks)
    c = T[15]; g = lambda t: t + .7 * min(max(t - c, 0), 6 * S)      # broadens at the end of the verse, every time
    base, marks = stretch(base, marks, g); plan = [
        [('break', 10, 2, 1.1), ('restart', 21, 2, 3.4), ('break', 28, 3, 1.4)],
        [('restart', 6, 3, 1.8), ('break', 21, 2, 1.9)],
        [('break', 21, 2, 1.0)],
        [('break', 26, 0, .8)]]
    truth = []
    for j, P in enumerate(plan):
        rng = random.Random(40 + j); n, m = humanise(base, marks, rng, base[-1][1] + 9); ev = []
        for kind, bar, e, amt in sorted(P, key=lambda x: -x[1]):
            t = dict(m)[bar] + e * S * 1.0; t = min((x[0] for x in n), key=lambda a: abs(a - t))
            if kind == 'break': n, m = add_break(n, m, t, amt, True)
            else: n, m = add_restart(n, m, t, amt, .7)
            ev.append([kind, bar, round(t, 2), amt])
        y = render(n, 'guitar-acoustic', .7, [.15, .3, .2, .25][j], [26, 30, 28, 32][j], 'pink', 90 + j)
        sf.write('/tmp/x.wav', y, SR); subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', '/tmp/x.wav', '-b:a', '56k', f'{out}/take{j + 1}.mp3'], check=True)
        truth.append(dict(events=ev, bars=m, dur=len(y) / SR))
    json.dump(truth, open(f'{out}/truth.json', 'w')); print([round(t['dur']) for t in truth], bars)
