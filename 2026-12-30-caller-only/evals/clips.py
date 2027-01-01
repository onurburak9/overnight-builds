"""The calls you can hear on the page. Everything in them is from Harper Valley (CC BY 4.0), so the 'TV' is another speaker of that set talking without a break, put through a made-up room.
The agent's voice is the recorded human agent, heard only while sim.py says a LiveKit agent would be heard. usage: clips.py WORK_DIR MIX_DIR OUT_DIR SID:DB:VOICE_SID ..."""
import json, os, random, subprocess, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, soundfile as sf
from evals.mix import SR, T, active, fftconvolve, load, pcm, phone, room, vad
from evals.gate import loud
from evals.sim import F, sim, judge
def runs(v): 
    o = []
    for i, x in enumerate(v):
        if o and o[-1][2] == x: o[-1][1] = round((i + 1) * F, 2)
        else: o.append([round(i * F, 2), round((i + 1) * F, 2), x])
    return o
if __name__ == '__main__':
    w, d, out = sys.argv[1:4]; S = {s['sid']: s for s in json.load(open(f'{d}/scenes.json')) if s['kind'] == 'clean'}; J = []
    for n, a in enumerate(sys.argv[4:]):
        sid, down, vs = a.split(':'); s = S[sid]; r = random.Random(a); c = np.load(f"{d}/{s['id']}.npz")['clean'].astype(np.float32) / 32767; N = len(c); b = np.zeros(0, np.float32)
        for v in vs.split(','):
            x = load(f'{w}/audio/agent/{v}.wav'); 
            for i, j in T.segments(vad(pcm(x))): b = np.concatenate([b, x[int(i * SR):int(j * SR)], np.zeros(int(r.uniform(.05, .3) * SR), np.float32)])
        b = np.resize(b, N); b = fftconvolve(b, room(r))[:N]; g = T.segments(vad(pcm(b / abs(b).max() * .5))); b = b * active(c, s['caller']) / active(phone(b), g) * 10 ** (-int(down) / 20); x = pcm(c + phone(b)); p, db = vad(x), loud(x); m = min(len(p), len(db)); ag = load(f'{w}/audio/agent/{sid}.wav'); ag = np.concatenate([np.zeros(max(0, N - len(ag)), np.float32), ag])[-N:]; L = active(ag, T.segments(vad(pcm(ag)))); ag = ag * active(c, s['caller']) / L * .9
        e = dict(id=n, sid=sid, down=int(down), dur=round(N / SR, 2), want=s['talk'], over=[(u['a'], u['b']) for u in s['put']], caller=s['caller'], level=[int(max(db[i:i + 4])) for i in range(0, m, 4)], arms=[])
        for kw, o in ((None, {}), ({}, dict(greet=1, back=1.))):
            q, tr = sim(s, p[:m], db[:m], kw, 3., trace=True, **o); y = np.zeros(N, np.float32); on = np.zeros(m, bool)
            for (t0, t1), z in zip(s['talk'], q):
                k = int(t0 * SR); st = [i for i in range(int(t0 / F), min(m, int(t1 / F) + 1)) if tr[i][0] == 'speaking' and z['late'] is not None and i * F >= t0 + z['late'] - F]
                for i in st: u = ag[k:k + 512]; y[i * 512:i * 512 + len(u)] = u; k += 512; on[i] = True
            y = phone(y); f = f'{out}/{n}-{"gate" if o else "plain"}'; sf.write(f + '.wav', np.clip((x[:N].astype(np.float32) / 32767 + y) * 1.6, -1, 1), SR); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f + '.wav', '-ac', '1', '-ar', '16000', '-b:a', '32k', f + '.mp3'], check=True); os.remove(f + '.wav')
            jd = judge(s, q); e['arms'].append(dict(on=[r_[:2] for r_ in runs(on.tolist()) if r_[2]], held=[r_[:2] for r_ in runs([not k for _, k, _ in tr]) if r_[2]], silent=round(sum(z['silent'] for z in q), 1), sec=round(sum(b - a for a, b in s['talk']), 1), kept=[z['kept'] for z in jd if not z['free']]))
        print(sid, down, e['dur'], [(z['silent'], z['sec'], z['kept']) for z in e['arms']]); J.append(e)
    json.dump(J, open(f'{out}/calls.json', 'w'), separators=(',', ':'))
