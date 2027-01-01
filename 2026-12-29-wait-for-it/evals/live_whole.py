"""StreamAdapter against waitfor/whole.py, live: real answers in real time into a real AgentSession, LiveKit's own voice and turn detectors, and a real
recogniser (Parakeet, run here through sherpa-onnx) as the speech-to-text that can't stream. Scored on what the agent's code is handed when the turn
is over: is the whole number in it, right, in one turn. usage: live_whole.py WORK_DIR MODELS_DIR N [AT_ONCE] [SEED] [--show] [--whole: that one alone]"""
import asyncio, concurrent.futures, random, sys, time; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, soundfile as sf
from livekit.agents import Agent, AgentSession, inference, llm, stt as S
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, NOT_GIVEN
from evals.parity import Line, LOG
from evals.digits import digits
from evals.real_words import *
from evals.real_stt import make
from waitfor.questions import asked
from waitfor.patience import Patience
from waitfor.whole import WholeAnswer
ARMS = ('WholeAnswer',) if '--whole' in sys.argv else ('StreamAdapter', 'with Patience', 'WholeAnswer')
class Parakeet(S.STT):
    def __init__(self, r, pool): super().__init__(capabilities=S.STTCapabilities(streaming=False, interim_results=False)); self.r, self.pool, self.calls = r, pool, []
    async def _recognize_impl(self, buffer, *, language=NOT_GIVEN, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        x = np.frombuffer(buffer.data, np.int16).astype(np.float32) / 32768; z = np.zeros(buffer.sample_rate // 3, np.float32); a = time.time()
        def go(): q = self.r.create_stream(); q.accept_waveform(buffer.sample_rate, np.concatenate([z, x, z])); self.r.decode_stream(q); return q.result.text.strip()
        y = await asyncio.get_running_loop().run_in_executor(self.pool, go); self.calls.append((buffer.duration, time.time() - a)); return S.SpeechEvent(type=FINAL, alternatives=[S.SpeechData(language='en', text=y)])
FINAL = S.SpeechEventType.FINAL_TRANSCRIPT
class Ear(Agent):
    def __init__(self): super().__init__(instructions=''); self.turns = []
    async def on_user_turn_completed(self, ctx, new_message): self.turns.append((time.time(), new_message.text_content or '')); self.session._conversation_item_added(new_message)      # LiveKit does this when there is an LLM
async def live(t, w, r, pool, how):
    x, _ = sf.read(f"{w}/audio/caller/{t['sid']}.wav", dtype='int16'); z = max(t['shift'], t['segs'][0]['a'] - 1.0); b = t['segs'][-1]['b']; a = z - t['shift']; y = np.concatenate([x[int(a*8000):int((b - t['shift'] + .4)*8000)], np.zeros(int(5*8000), np.int16)])
    LOG.set(dict(p=[], turns=[])); p = Parakeet(r, pool); v = inference.VAD(); e = WholeAnswer(stt=p, vad=v) if how == 'WholeAnswer' else S.StreamAdapter(stt=p, vad=v); line = Line(y); ag = Ear()
    s = AgentSession(stt=e, vad=v, turn_handling={'turn_detection': inference.TurnDetector(version='v1-mini')}); s.input.audio = line
    if how == 'WholeAnswer': e.follow(s)
    keep = Patience(s, live=True) if how == 'with Patience' else None
    await s.start(ag); s._conversation_item_added(llm.ChatMessage(role='assistant', content=[t['ask'] + '?'])); await asyncio.sleep(len(y) / 8000 + .2); await s.aclose()
    sp = [g for g in t['segs'] if g['w']]; end = sp[-1]['b']; D = [(q - line.t0 + z, m) for q, m in ag.turns]
    return dict(cut=any(next((g['a'] for g in sp if g['a'] > d), 0) > d + SOUND for d, _ in D if d < end), wait=next((d - end for d, _ in D if d >= end - .2), np.nan), turns=[m for _, m in D], sent=sum(c for c, _ in p.calls), slow=[c for _, c in p.calls])
async def main(w, m, n, k, seed):
    T, _ = load(w); random.seed(seed); pick = random.sample([t for t in T if t['kind'] in KINDS and asked(t['ask']) in E.DONE and E.state(which(t), typed(t)[-1][1]) == 'complete' and sum(1 for g in t['segs'] if g['w']) > 1 and t['segs'][-1]['b'] - t['segs'][0]['a'] < 16], n)
    r = make(m, 'parakeet'); pool = concurrent.futures.ThreadPoolExecutor(3); sem = asyncio.Semaphore(k); H = [digits(typed(t)[-1][1]) for t in pick]
    async def one(t, p):
        async with sem: return await asyncio.create_task(live(t, w, r, pool, p))
    print(f'{n} answers with a pause inside and a whole number, all of them also given whole by the person who typed them')
    R = await asyncio.gather(*[one(t, p) for p in ARMS for t in pick])
    right = {}; who = np.array([t['who'] for t in pick]); print(f'{len(set(who))} callers')
    for i, name in enumerate(ARMS):
        L = R[i * n:(i + 1) * n]
        got = [any(digits(x) == h for x in l['turns']) for l, h in zip(L, H)]; alls = [digits(' '.join(l['turns'])) == h for l, h in zip(L, H)]; slow = [c for l in L for c in l['slow']]; right[name] = np.array(alls)
        print(f"{name:14s} every digit right in one turn {sum(got)} of {n}; right once all turns are put together {sum(alls)}; jumped in early {sum(l['cut'] for l in L)}; wait after the last word {np.nanmean([l['wait'] for l in L]):.2f} s, median {np.nanmedian([l['wait'] for l in L]):.2f}; no turn after the last word {sum(np.isnan(l['wait']) for l in L)}; audio sent {np.mean([l['sent'] for l in L]):.0f} s an answer; one recognition {np.median(slow):.2f} s, slowest {max(slow):.2f}")
    if len(ARMS) < 3: return
    d = right['WholeAnswer'] * 1. - right['with Patience']; lo, hi = boot(who, lambda i: 100 * d[i].mean(), 1000); print(f"every digit right, WholeAnswer minus Patience on pieces: {100*d.mean():+.0f} per 100 [{lo:+.0f}, {hi:+.0f}]; only the whole {(d > 0).sum()}, only the pieces {(d < 0).sum()}")
    for t, h, a, b in zip(pick, H, R[:n], R[-n:]):
        if '--show' in sys.argv: print(f"{t['id']}  {h}\n   pieces {a['turns']}\n   whole  {b['turns']}")
if __name__ == '__main__': v = [x for x in sys.argv[1:] if x[:2] != '--']; asyncio.run(main(v[0], v[1], int(v[2]), int(v[3]) if len(v) > 3 else 6, int(v[4]) if len(v) > 4 else 5))
