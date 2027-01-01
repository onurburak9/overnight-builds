"""Is the offline replay what a real LiveKit session does? Plays caller audio in real time into AgentSession (LiveKit's own
voice detector and local turn detector, defaults, nothing scripted) and compares every probability and every decision time
with evals/detect.py + lib/policy.py. usage: parity.py WORK_DIR N_TURNS [AT_ONCE]"""
import asyncio, collections, json, random, sys, time; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, soundfile as sf
from livekit import rtc
from livekit.agents import Agent, AgentSession, inference
from livekit.agents.voice import io, audio_recognition as AR
from livekit.agents.inference.eot import transports as TR
from evals.score import *
from evals.detect import lk as offline
from evals.vad_all import to16k
import contextvars
LOG = contextvars.ContextVar('log')
class Spy:
    def __init__(self): self.e = TR.__dict__['_native']()
    def predict(self, pcm, turn_samples=None):
        p = self.e.predict(pcm, turn_samples=turn_samples); LOG.get()['p'].append((time.time(), float(p), turn_samples / 16000)); return p
TR._native = TR._EOT; TR._EOT = Spy
_run = AR.AudioRecognition._run_eou_detection
class Line(io.AudioInput):
    """8 kHz phone audio in 20 ms frames, on the clock."""
    def __init__(self, x): super().__init__(label='line'); self.x = x; self.i = 0; self.t0 = None
    async def __anext__(self):
        if self.t0 is None: self.t0 = time.time()
        if self.i * 160 >= len(self.x): await asyncio.sleep(3600)
        await asyncio.sleep(max(0, self.t0 + (self.i + 1) * .02 - time.time()))
        f = self.x[self.i*160:(self.i+1)*160]; self.i += 1
        return rtc.AudioFrame(np.pad(f, (0, 160 - len(f))).astype(np.int16).tobytes(), 8000, 1, 160)
async def live(x):
    log = dict(p=[], turns=[]); LOG.set(log); line = Line(x)
    s = AgentSession(turn_handling={'turn_detection': inference.TurnDetector(version='v1-mini')}); s.input.audio = line
    await s.start(Agent(instructions=''))
    h = s._activity._audio_recognition._hooks; real = h.on_end_of_turn
    def end(info): log['turns'].append(time.time()); return real(info)
    h.on_end_of_turn = end
    await asyncio.sleep(len(x) / 8000 + .3); await s.aclose()
    return dict(p=[(a - line.t0, b, c) for a, b, c in log['p']], turns=[a - line.t0 for a in log['turns']])
async def main(w, n, k):
    T, P = load(w); random.seed(11); cand = [t for t in T if t['segs'][-1]['b'] - t['segs'][0]['a'] < 12]
    many = [t for t in cand if len(t['segs']) > 1]; pick = random.sample(many, n * 2 // 3) + random.sample([t for t in cand if len(t['segs']) == 1], n - n * 2 // 3)
    sem = asyncio.Semaphore(k); rows = []
    async def one(t):
        x, _ = sf.read(f"{w}/audio/caller/{t['sid']}.wav", dtype='int16'); a = max(0, t['segs'][0]['a'] - t['shift'] - 1.0); b = t['segs'][-1]['b'] - t['shift']
        y = np.concatenate([x[int(a*8000):int((b+.4)*8000)], np.zeros(int(3.2*8000), np.int16)])          # quiet after the turn: nobody answers here
        async with sem: r = await asyncio.create_task(live(y))
        z = to16k(y); segs = [(s['a']-t['shift']-a, s['b']-t['shift']-a) for s in t['segs']]
        from lib.turns import segments
        import livekit.local_inference as LI
        v = LI.VAD(); segs = segments([v.predict(z[i:i+512]) for i in range(0, len(z)-511, 512)])          # segments of this very clip
        ex = dict(p=[], turns=[]); clip = dict(segs=[dict(a=u, b=e, w=['x']) for u, e in segs], spoken=None)
        def prob(_, j, s, g): q = offline(z, segs[s][0], segs[j][1], g); ex['p'].append((segs[j][1] + Q.HEARD, q)); return q
        rule = Q.detector(prob, THR, .3, 2.5)
        def pol(_, j, s, g): d = rule(_, j, s, g); nx = segs[j+1][0] if j + 1 < len(segs) else 99; ex['turns'] += [segs[j][1] + d] * (nx + Q.ONSET > segs[j][1] + d); return d
        Q.play(clip, pol, .7)
        return t['id'], r, ex
    return await asyncio.gather(*[one(t) for t in pick])
if __name__ == '__main__':
    w, n = sys.argv[1], int(sys.argv[2]); k = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    R = asyncio.run(main(w, n, k)); dp = []; dt = []; miss = extra = same = 0
    for i, r, e in R:
        for tt, q in e['p']:
            m = [x for x in r['p'] if abs(x[0] - tt) < .2]
            if m: dp.append(m[0][1] - q); same += (m[0][1] >= THR) == (q >= THR)
            else: miss += 1
        ok = len(r['turns']) == len(e['turns'])
        if ok: dt += [a - b for a, b in zip(r['turns'], e['turns'])]
        else: extra += 1; print('decisions differ', i, np.round(r['turns'], 2), np.round(e['turns'], 2), [(round(a, 2), round(b, 3)) for a, b, c in r['p']], [(round(a, 2), round(b, 3)) for a, b in e['p']])
    dp, dt = np.abs(dp), np.array(dt)
    print(f'{len(R)} turns, {len(dp)} probabilities compared ({miss} without a match): median gap {np.median(dp):.4f}, 95% {np.percentile(dp,95):.4f}, max {dp.max():.4f}; same side of the threshold {same}/{len(dp)}')
    print(f'decisions: {len(dt)} matched, live minus offline median {np.median(dt)*1000:.0f} ms, 95% {np.percentile(np.abs(dt),95)*1000:.0f} ms; turns with a different number of decisions {extra}')
