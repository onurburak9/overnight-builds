"""The claim, live: real answers to "what is your address / phone number" played in real time into a real AgentSession, once with
LiveKit's defaults and once with waitfor/patience.py. LiveKit's own voice detector and turn detector; speech-to-text is a stand-in
that hands over the dataset's machine transcript 0.5 s after each stretch of speech. Compared with the replay, turn by turn.
usage: live.py WORK_DIR N_TURNS [AT_ONCE] [--read] [--only patience] [--words STT_DIR/parakeet.json]
With --words the text is what a real recogniser wrote for each stretch of speech (evals/real_stt.py), handed over at the same moment."""
import asyncio, json, random, sys, time; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import soundfile as sf
from livekit.agents import llm, Agent, AgentSession, inference, stt, DEFAULT_API_CONNECT_OPTIONS
from evals.parity import Line, LOG
from evals.score import *
from evals.simple import state, which
from waitfor.patience import Patience
LAG, SOUND = .5, .7; READ = '--read' in sys.argv      # --read: the question comes from the agent's own line, not from asking()
class Script(stt.STT):
    """finals: [(seconds into the audio, text)]"""
    def __init__(self, finals): super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=False)); self.finals = finals
    async def _recognize_impl(self, *a, **k): raise NotImplementedError
    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS): return Stream(self, conn_options)
class Stream(stt.RecognizeStream):
    def __init__(self, s, c): super().__init__(stt=s, conn_options=c); self.todo = list(s.finals)
    async def _run(self):
        t = 0
        async for f in self._input_ch:
            if isinstance(f, self._FlushSentinel): continue
            t += f.samples_per_channel / f.sample_rate
            while self.todo and self.todo[0][0] <= t: self._event_ch.send_nowait(stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language='en', text=self.todo.pop(0)[1])]))
async def live(t, w, patient, real=None):
    x, _ = sf.read(f"{w}/audio/caller/{t['sid']}.wav", dtype='int16'); z = max(0, t['segs'][0]['a'] - 1.0); b = t['segs'][-1]['b']; a = z - t['shift']
    y = np.concatenate([x[max(0, int(a*8000)):int((b - t['shift'] + .4)*8000)], np.zeros(int(4.8*8000), np.int16)]); z += max(0, -a); fin = []; k = 0; W = t['heard']
    for s in t['segs']:
        n = sum(e <= s['b'] + .15 for _, e in W)
        if n > k: fin.append((s['b'] - z + LAG, ' '.join(v for v, _ in W[k:n]))); k = n
    if real is not None: fin = [(b - .25 - z + LAG, x) for b, x in real[t['id']]]
    LOG.set(dict(p=[], turns=[])); line = Line(y); s = AgentSession(turn_handling={'turn_detection': inference.TurnDetector(version='v1-mini')}, stt=Script(fin)); s.input.audio = line; await s.start(Agent(instructions=''))
    at = []; h = s._activity._audio_recognition._hooks; go = h.on_end_of_turn; h.on_end_of_turn = lambda i: (at.append(time.time()), go(i))[1]
    keep = Patience(s, live=True) if patient else None          # keep the name: a dropped block is closed at once
    if patient and READ: s._conversation_item_added(llm.ChatMessage(role='assistant', content=[t['ask'] + '?']))
    elif patient: block = keep.asking(which(t)); block.__enter__()
    await asyncio.sleep(len(y) / 8000 + .2); await s.aclose(); D = [v - line.t0 + z for v in at]
    sp = [g for g in t['segs'] if g['w']]; end = sp[-1]['b']; cut = any(next((g['a'] for g in sp if g['a'] > d), 0) > d + SOUND for d in D if d < end)
    return dict(cut=cut, delay=next((d for d in D if d >= end), np.nan) - end, n=len(D), at=[round(d, 2) for d in D])
async def main(w, n, k):
    T, P = load(w); lk = Q.lk(P); random.seed(4); pick = random.sample([t for t in T if t['kind'] in ('address', 'phone number') and t['heard'] and t['segs'][-1]['b'] - t['segs'][0]['a'] < 25], n); sem = asyncio.Semaphore(k)
    base = Q.detector(lk, THR, .3, 2.5)
    from waitfor.patience import HOLD
    R = {'defaults': (0, Q.after_words(base, LAG)), 'patience': (1, Q.hold(base, HOLD, state, LAG, Q.surely(lk, THR)))}
    real = json.load(open(sys.argv[sys.argv.index('--words') + 1])) if '--words' in sys.argv else None
    if real:
        from evals.real_words import drop_in, stt as reader
        R['patience'] = (1, drop_in(base, Q.surely(lk, THR), reader('parakeet', real)))
    async def one(t, p):
        async with sem: return await asyncio.create_task(live(t, w, p, real))
    for name, (p, pol) in R.items():
        if '--only' in sys.argv and name != sys.argv[sys.argv.index('--only') + 1]: continue
        L = await asyncio.gather(*[one(t, p) for t in pick]); E = [Q.play(t, pol, SOUND) for t in pick]; c = np.array([l['cut'] for l in L]); e = np.array([r['cut'] is not None for r in E]); d = np.array([l['delay'] for l in L]); q = np.array([r['delay'] for r in E])
        print(f'{name}: live, jumped in {c.sum()} of {n}, wait after the last word mean {np.nanmean(d):.2f} s, median {np.nanmedian(d):.2f}; replay {e.sum()} of {n}, {q.mean():.2f} s, {np.median(q):.2f}; same verdict on {(c == e).sum()} of {n}; no reply {np.isnan(d).sum()}', flush=True)
        for t, l, r in zip(pick, L, E):
            if l['cut'] != (r['cut'] is not None): print('   differs', t['id'], l, r['cut'], r['wasted'], [(round(g['a'], 2), round(g['b'], 2)) for g in t['segs']])
if __name__ == '__main__': asyncio.run(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 6))
