"""The conversations you can hear on the page: talk.py with a voice. Real sessions with LiveKit's automatic gain on, once as it comes and once with the gate. The caller and the voice in the room are recorded people (Harper Valley, CC BY 4.0),
the agent reads lines written for this call in a public-domain computer voice (Piper, LJ Speech); there is no LLM in it. usage: demo.py WORK_DIR MIX_DIR OUT_DIR"""
import asyncio, hashlib, json, os, random, subprocess, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np, soundfile as sf
from scipy.signal import resample_poly
from evals.mix import SR, T, active, fftconvolve, load, pcm, phone, room, vad
from evals import talk
CALLS = [dict(sid='0bc276cb4aa24507', down=9, title='Paying a bill', room=['02fd023b18d246d0', '06f5d96bd7e64511', '07c661a60f194d1b', '1318c617f2ed4b1d'], lines=[
    'Thank you for calling Harper Valley National Bank. How can I help you today?', 'Sure. Which company would you like to pay?', 'Got it. What is the street address on the bill?', 'And which city and state is that?', 'Thank you. What is the zip code?', 'And how much would you like to pay?', 'Done. The payment goes out today. Have a good day.']),
  dict(sid='02fd023b18d246d0', down=12, title='Ordering a checkbook', room=['0b153339c9184252', '0c7b8cd8a7374ffc', '14ec9f4c914f4a38', '1551f1f837c346c8'], lines=[
    'Thank you for calling Harper Valley National Bank. How can I help you today?', 'Sure. What address should I send it to?', 'Let me check that I have it right. Could you say the address once more?', 'Thank you. It will be there in about a week.', 'Is there anything else?', 'Thank you for calling. Goodbye.'])]
def say(texts):
    k = os.path.expanduser('~/m/vits-piper-en_US-ljspeech-medium/en_US-ljspeech-medium.onnx'); d = os.path.expanduser('~/m/said'); os.makedirs(d, exist_ok=True); out = []
    for x in texts:
        f = f"{d}/{hashlib.sha1(x.encode()).hexdigest()[:12]}.wav"
        if not os.path.exists(f): subprocess.run(['uvx', '--from', 'piper-tts', 'piper', '-m', k, '-f', f, '--', x], check=True, stderr=subprocess.DEVNULL)
        a, sr = sf.read(f, dtype='float32'); y = resample_poly(a, 24000, sr); out.append((np.clip(y / abs(y).max() * .5, -1, 1) * 32767).astype(np.int16))
    return out
def scene(w, d, c):
    s = next(s for s in json.load(open(f'{d}/scenes.json')) if s['sid'] == c['sid'] and s['kind'] == 'clean'); r = random.Random(c['sid']); z = np.load(f"{d}/{s['id']}.npz")['clean']; b = np.zeros(0, np.float32)
    for v in c['room']:
        x = load(f'{w}/audio/agent/{v}.wav')
        for i, j in T.segments(vad(pcm(x))): b = np.concatenate([b, x[int(i * SR):int(j * SR)], np.zeros(int(r.uniform(.05, .3) * SR), np.float32)])
    b = fftconvolve(b, room(r))[:len(b)]; g = T.segments(vad(pcm(b / abs(b).max() * .5))); f = z.astype(np.float32) / 32767; b = b * active(f, s['caller']) / active(phone(b), g) * 10 ** (-c['down'] / 20); return s, dict(clean=z, bed=pcm(phone(b)))
def go(a):
    w, d, c, arm = a; s, z = scene(w, d, c); L = say(c['lines']); talk.LONG = 75.; _, r = asyncio.run(talk.one(s, z, arm, dict(agc=1), L)); n = int(r['end'] * SR); y = z['bed'].astype(np.float32)[np.arange(n) % len(z['bed'])]; T_ = talk.turns(s, z)
    for (p, _), k in zip(r['spoke'], r['said']): i = int(p * SR); u = T_[k][:max(0, n - i)]; y[i:i + len(u)] += u
    for p, q, end, _, start, k in r['on']:
        x = phone(resample_poly(L[min(k, len(L) - 1)].astype(np.float32) / 32767, SR, 24000)) * 32767; u = x[int(start * SR):int(end * SR)][:max(0, n - int(p * SR))]; y[int(p * SR):int(p * SR) + len(u)] += u
    return dict(r, arm=arm), y
if __name__ == '__main__':
    w, d, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True); J = []
    CALLS.reverse()
    for c in CALLS: say(c['lines'])
    with mp.get_context('spawn').Pool(2) as p: R = p.map(go, [(w, d, c, a) for c in CALLS for a in ('off', 'gate')], chunksize=1)
    for n, c in enumerate(CALLS):
        e = dict(title=c['title'], down=c['down'], lines=c['lines'], todo=R[2 * n][0]['todo'], arms=[])
        for r, y in R[2 * n:2 * n + 2]:
            f = f"{out}/talk-{n}-{r['arm']}"; sf.write(f + '.wav', np.clip(y / 32767 * 1.6, -1, 1), SR); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f + '.wav', '-ac', '1', '-ar', '16000', '-b:a', '32k', f + '.mp3'], check=True); os.remove(f + '.wav')
            e['arms'].append(dict(done=talk.judge(r)['done'], dur=round(r['end'], 1), said=[[round(p, 1), round(q, 1), k, t] for (p, q), k, t in zip(r['spoke'], r['said'], r['ref'])], on=[[round(p, 2), round(q, 2), round(x, 1), round(m, 1), k] for p, q, x, m, _, k in r['on']], wrote=[[round(t, 1), x] for t, x in r['asked']])); print(c['title'], r['arm'], talk.show([r]))
        J.append(e)
    json.dump(J, open(f'{out}/talk.json', 'w'), separators=(',', ':'))
