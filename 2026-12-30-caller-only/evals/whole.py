"""The same calls through a real AgentSession in real time, scored like sim.py, to see whether the replay can be trusted.
The agent has a sentence to say when the recorded one spoke, the mixed line is its microphone.
usage: whole.py MIX_DIR HEAR_DIR SPLIT KIND FROM TO in|out off|on OUT.json [name=value,...]"""
import asyncio, json, sys, time; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np
from evals.live import Mic, Ear, Words, rtc
class Mouth(Ear):
    """Asked to pause again and again, notes it once."""
    def pause(self):
        if not self.paused: super().pause()          # LiveKit asks again at every step of the voice
async def voice(sec):
    for _ in range(int(sec / .05)): yield rtc.AudioFrame(bytes(2400), 24000, 1, 1200)
async def one(s, x, warm, live, kw):
    kw = dict(kw); kw_greet = kw.pop('greet', 0); high = kw.pop('on', .5); back = kw.pop('back', 2.); minw = kw.pop('minw', 0); ears = kw.pop('ears', 0); log = []; need = kw.pop('need', 6); much = kw.pop('much', 4)
    from livekit.agents import Agent, AgentSession, inference
    from calleronly import LoudVAD
    from evals.ears import Kroko
    class Hush(Agent):
        async def stt_node(self, audio, settings):
            src = Agent.default.stt_node(self, v.hush(audio, much=much, turn=False), settings)
            async for ev in v.words(src, need=need) if need else src:
                if ev.type == 'final_transcript': log.append((round(time.time() - mic.t, 2), v._now(), ev.alternatives[0].text))
                yield ev
    v = LoudVAD(inference.VAD(activation_threshold=high), live=live, **kw); ear = Mouth(); mic = Mic(x); a = AgentSession(vad=v, stt=Kroko() if ears else Words(False), turn_handling={'turn_detection': 'vad', 'interruption': {'false_interruption_timeout': back, 'min_words': int(minw)}}, aec_warmup_duration=3 if warm else 0); v.follow(a)
    a.input.audio = mic; a.output.audio = ear; await a.start((Hush if ears and live else Agent)(instructions='')); out = []
    while mic.t is None: await asyncio.sleep(.01)
    for b, e in s['talk']:
        await asyncio.sleep(max(0, mic.t + b - time.time())); n = len(ear.stops); late = None; g = kw_greet and b == s['talk'][0][0]
        if b != s['talk'][0][0]: a.clear_user_turn()          # a reply comes once the turn before it was taken, so none is left open
        h = (await v.greet(a, 'one two three', audio=voice(e - b + 1))) if g and live else a.say('one two three', audio=voice(e - b + 1), allow_interruptions=False) if g else a.say('one two three', audio=voice(e - b + 1)); quiet = 0.; k = 0
        while time.time() < mic.t + e: await asyncio.sleep(.02); k += 1; q = ear.task is None or ear.paused; quiet += q; late, n = (time.time() - mic.t - b, len(ear.stops)) if late is None and not q else (late, n)
        out.append(dict(late=late, stops=[t - mic.t for w, t in ear.stops[n:] if w != 'resume' and late is not None], silent=quiet / k * (e - b), n=(e - b) / .032))
        h.interrupt(force=True); ear.clear_buffer(); ear.paused = False; await asyncio.sleep(.05)
    await asyncio.wait([asyncio.ensure_future(a.aclose())], timeout=3); return s['id'], out, log, v.dropped
def part(a):
    S, d, warm, live, kw = a
    async def go(): return await asyncio.gather(*[one(s, np.load(f"{d}/{s['id']}.npz")['mix'], warm, live, kw) for s in S])
    return asyncio.run(go())
if __name__ == '__main__':
    import os; EX = {k: int(v) for k, v in (x.split('=') for x in os.environ.get('EXTRA', '').split(',') if x)}      # ears=1: a real recogniser; minw=2: LiveKit's min_words; much=99: hush hands over only when the agent is stopped
    d, v, sp, kind, fr, to, io, on, dest = sys.argv[1:10]; from evals.sim import parse, load, sim, judge, sums
    S = sorted([s for s in json.load(open(f'{d}/scenes.json')) if s['split'] == sp and s['kind'] == kind and s['talk'] and 15 < s['dur'] < 60], key=lambda s: s['id'])[int(fr):int(to)]; kw, lk = parse(sys.argv[10]) if len(sys.argv) > 10 else ({}, {})
    with mp.get_context('spawn').Pool(4) as p: Q = [r for q in p.map(part, [(S[i::4], d, io == 'in', on == 'on', dict(kw or {}, **lk, **EX)) for i in range(4)]) for r in q]; R = {i: o for i, o, *_ in Q}
    L, O = [], []
    for s in S: L += judge(s, R[s['id']]); O += judge(s, sim(s, *load(s, d, v), kw if on == 'on' else None, 3. if io == 'in' else 0., think=0., **lk))
    k = [(a['stop'], b['stop']) if a['free'] else (a['kept'], b['kept']) for a, b in zip(L, O)]; f = lambda r: '{n} free sentences: silent {silent:.0f}% late {late:.0f}% stopped {stop:.0f}%; {k} interruptions: kept {kept:.0f}%'.format(**sums(r))
    print(f'{kind} {io}bound gate {on}, {len(S)} calls\n  live   {f(L)}\n  replay {f(O)}\n  same outcome {sum(a == b for a, b in k)} of {len(k)}'); json.dump(dict(io=io, on=on, kind=kind, live=L, replay=O, raw=R, said={i: l for i, _, l, _ in Q}, dropped={i: l for i, *_, l in Q}), open(dest, 'w'))
