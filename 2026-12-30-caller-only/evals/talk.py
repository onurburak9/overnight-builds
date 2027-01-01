"""Whole conversations in real sessions, in real time: LiveKit's local turn detector, a real streaming recogniser, a stand-in for the LLM and the TTS that answers every turn with 3 s of speech.
The caller is played by recorded turns of one real caller, one after the other: they go on half a second after an answer they could hear nearly all of (80%), and say the same again when nothing has been heard for 6 s. The room goes on all the time.
Counted: turns that got their answer, how long that took, answers nobody asked for (nothing new was said), answers begun while the caller still spoke, and words in the caller's turn that they didn't say.
Options of the room and the caller, for any arm: agc=1 LiveKit's automatic gain; level=6 the room is this many dB under the caller in every call; since=15 the room starts after this many seconds (a TV switched on); cut=1 the caller speaks over every second answer, one second into it.
turn=0, 1 and 2 are hush(turn=False) (the default), True and 'end', after=.7 its wait.
usage: talk.py MIX_DIR SPLIT KIND FROM TO off|own|gate[,name=value...] OUT.json"""
import asyncio, collections, json, re, sys, time; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import multiprocessing as mp, numpy as np
from evals.live import rtc, io
from evals.whole import Mouth, voice
SR, LONG, SAYS, GIVE_UP, GAP, ENOUGH = 16000, 50., 3., 6., .5, .8
def turns(s, z, most=8):
    """The caller's turns in the recording: speech joined across gaps under 1.2 s, at least 0.6 s of it."""
    t = []
    for a, b in s['caller']:
        if any(a < u['b'] and b > u['a'] for u in s['put']): continue
        if t and a - t[-1][1] < 1.2: t[-1][1] = b; t[-1][2] += b - a
        else: t.append([a, b, b - a])
    return [z['clean'][int(max(0, a - .15) * SR):int((b + .2) * SR)] for a, b, n in t if n >= .6][:most]
class Line(io.AudioInput):
    """The room without end, and what the caller says when they say it."""
    def __init__(self, bed, agc=False, since=0): self.since = since; super().__init__(label='line'); self.bed, self.i, self.t, self.say = bed.astype(np.int32), 0, None, np.zeros(0, np.int32); self.apm = rtc.AudioProcessingModule(auto_gain_control=True) if agc else None      # agc: what LiveKit's room input does to every frame unless told not to
    async def __anext__(self):
        self.t = self.t or time.time(); a = self.i * 800; self.i += 1; await asyncio.sleep(max(0, self.t + self.i * .05 - time.time())); y = self.bed[np.arange(a, a + 800) % len(self.bed)] * (a >= self.since * SR); u, self.say = self.say[:800], self.say[800:]; y[:len(u)] += u
        y = np.clip(y, -32768, 32767).astype(np.int16)
        if self.apm is not None:
            for k in range(0, 800, 160): f = rtc.AudioFrame(y[k:k + 160].tobytes(), SR, 1, 160); self.apm.process_stream(f); y[k:k + 160] = np.frombuffer(f.data, np.int16)
        return rtc.AudioFrame(y.tobytes(), SR, 1, 800)
def heard_alone(x):
    """What the same recogniser writes for this turn without the room."""
    from evals.ears import model
    r = model(); q = r.create_stream(); q.accept_waveform(SR, np.concatenate([x, np.zeros(SR, np.int16)]).astype(np.float32) / 32768)
    while r.is_ready(q): r.decode_stream(q)
    return r.get_result(q).strip()
bag = lambda t: collections.Counter(re.findall(r"[a-z']+", ' '.join(t).lower()))
async def one(s, z, arm, kw, lines=None):      # lines: what the agent says, as 24 kHz sound, one for each thing the caller has said so far; None: 3 s of nothing
    from livekit.agents import Agent, AgentSession, inference, llm
    from calleronly import LoudVAD
    from evals.ears import Kroko
    class NoLLM(llm.LLM):
        def chat(self, **k): raise NotImplementedError
    kw = dict(kw); live = arm == 'gate'; v = LoudVAD(inference.VAD(activation_threshold=.95 if arm == 'own' else .5), live=live, **{k: x for k, x in kw.items() if k not in ('need', 'turn', 'agc', 'own', 'level', 'since', 'cut', 'after')}); ear = Mouth(); line = Line(z['bed'] * (10 ** ((s['down'] - kw['level']) / 20) if 'level' in kw else 1.), since=kw.get('since', 0), agc=bool(kw.get('agc', 0))); asked = []; heard = []
    lens = lambda k: SAYS if lines is None else len(lines[min(k, len(lines) - 1)]) / 24000
    async def speak(k):
        for i in range(0, len(x := lines[min(k, len(lines) - 1)]), 1200): yield rtc.AudioFrame(np.pad(x[i:i + 1200], (0, max(0, i + 1200 - len(x)))).tobytes(), 24000, 1, 1200)
    class A(Agent):
        async def llm_node(self, ctx, tools, settings): await asyncio.sleep(.4); return 'one two three'
        async def tts_node(self, text, settings):
            async for _ in text: pass
            async for f in (voice(SAYS) if lines is None else speak(len(set(said)))): yield f
        async def stt_node(self, audio, settings):
            src = Agent.default.stt_node(self, v.hush(audio, turn={0: False, 1: True, 2: 'end'}[kw.get('turn', 0)], after=kw.get('after', 1.)) if live else audio, settings)
            async for ev in (v.words(src, **{k: kw[k] for k in ('need', 'own') if k in kw}) if live else src): yield ev
    a = AgentSession(vad=v, stt=Kroko(), llm=NoLLM(), aec_warmup_duration=0, turn_handling={'turn_detection': inference.TurnDetector(), 'interruption': {'false_interruption_timeout': {'off': 2., 'own': .5}.get(arm, 1.)}}); v.follow(a); a.input.audio = line; a.output.audio = ear
    a.on('conversation_item_added', lambda e: asked.append((time.time() - line.t, e.item.text_content)) if getattr(e.item, 'role', '') == 'user' else None); await a.start(A(instructions=''))
    while line.t is None: await asyncio.sleep(.01)
    now = lambda: time.time() - line.t; T = turns(s, z); refs = [heard_alone(x) for x in T]; spoke = []; on = []; cuts = []
    async def watch():
        was = False
        while True:                                             # when the agent is heard, to 20 ms
            is_ = ear.task is not None and not ear.paused
            if is_ and not was: on.append([now(), None, ear.pos, max(ear.have, lens(len(set(said)))), ear.pos, len(set(said))])
            if is_: on[-1][2] = ear.pos
            if was and not is_: on[-1][1] = now()
            was = is_; await asyncio.sleep(.02)
    said = []; w = asyncio.create_task(watch()); await asyncio.sleep(1.)
    if live: await v.say(a, 'one', audio=voice(SAYS) if lines is None else speak(0))
    else: a.say('one', audio=voice(SAYS) if lines is None else speak(0), allow_interruptions=arm != 'own')
    mark = 0.; i = 0; over = []; fresh = -1.                                            # mark: when they last stopped speaking; i: the turn to say next
    while now() < LONG:
        await asyncio.sleep(.02); h = [o for o in on if o[1] is None or o[1] > mark]; speaks = [o for o in on if o[1] is None]; full = any(o[2] >= ENOUGH * o[3] and o[1] is not None and o[0] > fresh for o in h); quiet = now() - max([mark] + [now() if o[1] is None else o[1] for o in h])
        if kw.get('cut') and i % 2 and i < len(T) and speaks and len(over) <= i // 2 and now() - speaks[0][0] >= 1.: fresh = now() + .3; over.append([now(), i]); x = T[i]; i += 1
        elif full and quiet > GAP:
            if i == len(T): break
            x = T[i]; i += 1
        elif quiet > GIVE_UP: x = T[max(0, i - 1)]; i = max(1, i)       # nobody there? once more
        else: continue
        if now() + len(x) / SR + lens(i) > LONG: break
        said.append(i - 1); b = now(); line.say = x.astype(np.int32); await asyncio.sleep(len(x) / SR); mark = now(); spoke.append((b, mark - .2))
    w.cancel(); end = now()
    await asyncio.wait([asyncio.ensure_future(a.aclose())], timeout=3); return s['id'], dict(who=s['who'], down=s['down'], spoke=spoke, said=said, todo=len(T), ref=[refs[k] for k in said], on=[[p, q or end, *n] for p, q, *n in on], asked=asked, dropped=v.dropped, over=over, end=end, stops=[(k, t - line.t) for k, t in ear.stops])
def part(a):
    S, d, arm, kw = a
    async def go(): return await asyncio.gather(*[one(s, np.load(f"{d}/{s['id']}.npz"), arm, kw) for s in S])
    return asyncio.run(go())
def judge(r):
    S, on = r['spoke'], r['on']; new = {}; took = []; first = []; early = extra = done = 0; full_ = set()
    for (a, b), k in zip(S, r['said']): new.setdefault(k, (a, b))
    skip = {k - 1 for _, k in r.get('over', [])}; K = sorted(new); last = max([b for _, b in S] + [0])
    for i, k in enumerate(K):
        a, b = new[k]; nxt = new[K[i + 1]][0] if i + 1 < len(K) else r['end'] + 1; h = [o for o in on if a + .3 < o[0] < nxt]; f = [o for o in h if o[2] >= ENOUGH * o[3]]
        if h: first.append(max(0., h[0][0] - b)); early += h[0][0] < b - .1 and k not in {q for _, q in r.get('over', [])}
        if f: full_.add(k)
        if k in skip: continue
        if f: done += 1; took.append(f[0][1] - b); extra += sum(o[0] > f[0][1] + .3 for o in h)
    h, q = bag([x for _, x in r['asked']]), bag(r['ref']); stop = sum(any(o[0] <= t and t < o[1] <= t + 1.5 and o[2] < .95 * o[3] for o in on) for t, _ in r.get('over', [])); after = sum(k in full_ for _, k in r.get('over', []))
    return dict(turns=len(K) - len(skip & set(K)), over=len(r.get('over', [])), stop=stop, after=after, done=done, again=len(S) - len(K), first=first, took=took, early=early, extra=extra, room=sum((h - q).values()), lost=sum((q - h).values()), words=sum(q.values()), all=done == r['todo'], todo=r['todo'], end=r['end'])
def show(R):
    J = [judge(r) for r in (R.values() if isinstance(R, dict) else R)]; S = lambda k: sum(j[k] for j in J); w, m = [x for j in J for x in j['first']], lambda v: round(float(np.median(v)), 1) if v else None
    return dict(calls=len(J), turns=S('turns'), answered=f"{100 * S('done') / max(1, S('turns')):.0f}%", all_done=S('all'), again=S('again'), first=m(w), slow=f"{100 * np.mean([x > 2 for x in w]):.0f}%", took=m([x for j in J for x in j['took']]), early=S('early'), extra=S('extra'), over=S('over'), stopped=S('stop'), then_answered=S('after'), room=f"{100 * S('room') / max(1, S('words')):.0f}%", lost=f"{100 * S('lost') / max(1, S('words')):.0f}%")
if __name__ == '__main__':
    d, sp, kind, fr, to, arm, dest = sys.argv[1:8]; arm, *o = arm.split(','); kw = {k: float(x) if '.' in x else int(x) for k, x in (y.split('=') for y in o)}
    S = [s for s in sorted((s for s in json.load(open(f'{d}/scenes.json')) if s['split'] == sp and s['kind'] == kind), key=lambda s: s['id']) if len(turns(s, np.load(f"{d}/{s['id']}.npz"))) >= 3][int(fr):int(to)]
    with mp.get_context('spawn').Pool(2) as p: R = dict(x for q in p.map(part, [(S[i::2], d, arm, kw) for i in range(2)]) for x in q)
    json.dump(R, open(dest, 'w')); print(sys.argv[2:7], show(R))
