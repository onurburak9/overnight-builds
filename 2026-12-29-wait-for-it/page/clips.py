"""Clips for the page: the question, the caller's turn, the person who answered; both sides on the shared clock.
usage: clips.py WORK_DIR"""
import json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, soundfile as sf
from evals.score import *
from evals.make_turns import call
IDS = ['90b30529ff314064:0', 'a6064e589c1943b2:1', 'bcc69e644ea447bb:1', '411127c6a6924257:1', 'd39ad80a611241c5:0', '0a37e848a9c04e0c:2', 'ca29f82756e94751:2', '636ef6361ef3447d:2']
if __name__ == '__main__':
    w = sys.argv[1]; T = {f"{t['sid']}:{t['k']}": t for t in json.load(open(f'{w}/turns.json'))}; out = []
    order = [f"{t['sid']}:{t['k']}" for t in json.load(open(f'{w}/turns.json'))]
    for n, i in enumerate(IDS):
        t = T[i]; s, sh, *_ = call(w, t['sid']); z = t['segs'][0]['a']; q = [u for u in s['agent'] if u['w'] and u['a'] < t['ask_end'] and u['b'] > t['ask_end'] - 4][0]['a']
        a = max(0, max(q, t['ask_end'] - 4.5) - .15); b = t['agent_next'] + 1.6; x = {}
        for r in ('agent', 'caller'):
            y, sr = sf.read(f"{w}/audio/{r}/{t['sid']}.wav"); y = np.concatenate([np.zeros(int(sh[r] * sr)), y]); y = np.pad(y, (0, max(0, int(b * sr) - len(y))))
            y = y[int(a * sr):int(b * sr)].copy(); f = int(.04 * sr); y[:f] *= np.linspace(0, 1, f); y[-f*4:] *= np.linspace(1, 0, f * 4); x[r] = y
        m = x['agent'] + x['caller']; m = m / max(.01, np.abs(m).max()) * .85
        sf.write(f'page/clips/{n}.mp3', np.repeat(m, 1), 8000, format='MP3')
        pk = {r: [round(float(v), 2) for v in (lambda e: np.minimum(1, e / max(e.max(), 1e-3)))(np.array([np.abs(y[k:k + 320]).max() for k in range(0, len(y), 320)]))] for r, y in x.items()}
        out.append(dict(file=f'clips/{n}.mp3', turn=order.index(i), dur=round(b - a, 3), zero=round(z - a, 3), askEnd=round(t['ask_end'] - a, 3), human=round(t['end'] + t['human'] - a, 3),
                        ask=t['ask'], words=[dict(a=round(s['a'] - a, 2), b=round(s['b'] - a, 2), t=' '.join(s['w'])) for s in t['segs']], peaks=pk))
    json.dump(out, open('page/clips.json', 'w'), separators=(',', ':')); print([(c['dur'], c['human']) for c in out])
