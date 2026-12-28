"""Whole calls with sound, start to finish: a real recording answers first, then a caller who listens to the agent's real voice and answers it.
Caller: the first answer, YES and NO are real AN4 people; other answers are a synthetic voice, always correct ("S as in Seattle"). The caller notices
EVERY mistake, so what goes wrong here is the agent's doing: speech-to-text, turn taking or the rules. Clock: end of the first answer to the result.
NOTICE=0.8 in the environment makes a caller who misses mistakes as the simulator's caller does (evals/simulate.py), to check that simulator with sound.
READ_WORDS=1 reads the letters a phone line blurs back with a word (assumed to be noticed like any clear mistake).
SECOND=kroko uses a second recogniser that streams, in place of Whisper on the whole turn. Such runs are kept apart: TAG names their files.
usage: calls.py tape ID ... ; calls.py run dev|held readback|second+ask letters|digits|mixed count [part/parts] ; calls.py report dev|held"""
import asyncio, glob, json, logging, os, sys, threading, time, zlib, numpy as np
from livekit.agents import Agent, AgentSession, tts
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from evals import an4, stt as S
from evals.align import align
from evals.live import First, Line, Second, Streaming
from evals.name_list import load
from evals.phone import resample
from evals.replies import tts as piper
from evals.transcribe import degrade
from sayback.flow import BLURRED, DIGIT, WORDS
from sayback.livekit_task import SayItBackTask
from tests.test_livekit_audio import Speaker
WORDY = "READ_WORDS" in os.environ; NOTICE, SECOND = float(os.environ.get("NOTICE", 1)), os.environ.get("SECOND", "whisper"); TAG = ("" if NOTICE == 1 else f"n{NOTICE:g}_") + ("" if SECOND == "whisper" else SECOND + "_") + ("words_" if WORDY else "") + os.environ.get("TAG", "")
RATE = 16000; cue = lambda c: f"{c} as in {WORDS[c]}" if c.isalpha() else DIGIT[c]

class Voice(tts.TTS):
    """The agent's voice (Piper). Made in one piece, so its making time counts as a real delay."""
    def __init__(self, p): super().__init__(capabilities=tts.TTSCapabilities(streaming=False), sample_rate=RATE, num_channels=1); self.p = p
    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS): return _Say(tts=self, input_text=text, conn_options=conn_options)
class _Say(tts.ChunkedStream):
    async def _run(self, out):
        x = await asyncio.to_thread(say, self._tts.p, self.input_text, 100); out.initialize(request_id="x", sample_rate=RATE, num_channels=1, mime_type="audio/pcm")
        out.push((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()); out.flush()
LOCK = threading.Lock()
def say(p, text, sid):
    with LOCK: a = p.generate(text, sid=sid, speed=1.0)
    return resample(np.asarray(a.samples, np.float32), a.sample_rate, RATE)

def noticed(value, u):
    """Does this caller object? The same draw for the same words read to the same person, so two policies meet the same luck."""
    if NOTICE == 1: return value != u["ref"]
    from evals.simulate import Caller, World
    return World.notices(None, Caller(notice=NOTICE), value, u["ref"], np.random.default_rng(zlib.crc32(f"n{NOTICE:g}_|{u['id']}|{value}".encode())), BLURRED if WORDY else "")

def answer(cap, step, u, yn, rng):
    """What the caller says now: (words, real recording or None)."""
    truth = u["ref"]
    if step.expect == "value": return (None, u["path"]) if cap.kind == "digits" else (", ".join(map(cue, truth)) + ".", None)
    if step.expect == "which":
        i, alt = cap._at; ops = [a for op, a, b in align(truth, cap.value) if b == i]; k = ops[0] if ops else None
        if alt == "double":
            two = k is not None and (k and truth[k-1] == truth[k] or k + 1 < len(truth) and truth[k+1] == truth[k]); return (f"Double {cap.value[i]}." if two else f"Single {cap.value[i]}."), None
        return (cue(truth[k] if k is not None else cap.value[i]) + ".", None)
    if not noticed(cap.value, u): return None, yn["YES"][rng.integers(len(yn["YES"]))]
    wrong = [(op, a, b) for op, a, b in align(truth, cap.value) if op != "ok"]
    if len(wrong) == 1 and wrong[0][0] == "swap" and (NOTICE == 1 or rng.random() < 0.726): return f"No, it's {cue(truth[wrong[0][1]])}.", None
    return None, yn["NO"][rng.integers(len(yn["NO"]))]

async def call(u, policy, a, b, p, known, yn, sid, tape=None):
    """tape: a list that gets (seconds, AGENT|CALLER|heard|starts, text, sound), to listen to the call afterwards."""
    line, sp, log = Line(), Speaker(), []; done = asyncio.get_running_loop().create_future(); quiet = asyncio.Queue(); rng = np.random.default_rng(zlib.crc32(u["id"].encode()))
    kind = {"digits": "digits", "letters": "name", "mixed": "code"}[u["kind"]]; kw = dict(known=known) if kind == "name" else dict(length=len(u["ref"]))
    if WORDY: kw["read_words"] = BLURRED
    if policy.startswith("second"): kw |= dict(second=(Second if SECOND == "whisper" else Streaming)(b), second_wait=2.0)
    task = SayItBackTask(kind=kind, policy=policy, **kw); speak = task._say; heard = task._heard; t0 = time.perf_counter()
    def note(who, text, x=None): log.append(f"{who} {text}"); tape.append((time.perf_counter() - t0, who, text, x)) if tape is not None else None
    def spy(text): sp.line = text; note("AGENT", text); speak(text)
    async def ears(text, words): note("heard", text); await heard(text, words)
    async def other(first): t = time.perf_counter(); x = await wrote(first); waits.append([x, round(time.perf_counter() - t, 2)]); return x
    task._say, task._heard = spy, ears; wrote, waits = task._second_heard, []; task._second_heard = other          # what the second recogniser gave in time, and the wait
    class Host(Agent):
        async def on_enter(self): r = await task; done.done() or done.set_result((r, time.perf_counter()))
    s = AgentSession(stt=First(a), tts=Voice(p), turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.1, "max_delay": 0.3}})
    sp.on("playback_started", lambda e: tape.append((time.perf_counter() - t0, "starts", "", None)) if tape is not None else None); sp.on("playback_finished", lambda e: quiet.put_nowait(1)); s.input.audio = line; s.output.audio = sp; await s.start(Host(instructions="")); end = None; n = 0
    async def caller():
        nonlocal end, n
        while True:
            await quiet.get(); await asyncio.sleep(0.6); n += 1; step, cap = task._step, task._capture
            text, path = (None, u["path"]) if n == 1 else answer(cap, step, u, yn, rng); words = text or ("[clip]" if path == u["path"] else "[YES]" if path in yn["YES"] else "[NO]")
            x = an4.audio(path)[0] if path else await asyncio.to_thread(say, p, text, sid); x = np.pad(x, (0, max(0, 8000 - len(x)))); x = degrade(x, "phone", f"{u['id']}|{n}" if n > 1 else u["id"]); note("CALLER", words, x); line.play(x)
            if n == 1: end = time.perf_counter() + len(x) / RATE
    t = asyncio.create_task(caller())
    try: r, at = await asyncio.wait_for(done, 90); out = dict(status=r.status, value=r.value, right=r.value == u["ref"], sec=round(at - end, 1))
    except asyncio.TimeoutError: out = dict(status="stuck", value="", right=False, sec=90.0)
    t.cancel(); await s.aclose()
    if t.done() and not t.cancelled() and t.exception(): raise t.exception()
    return dict(id=u["id"], spk=u["spk"], kind=u["kind"], ref=u["ref"], policy=policy, turns=n, log=log, second=waits, **out)

async def main(which, policy, kind, count, part, parts):
    held = which == "held"; A = an4.load(); a, b, p, known = S.make("parakeet", 2), S.make(SECOND, 2), piper(), load()
    for r in (a, b): S.run(r, np.zeros(RATE, np.float32))
    yn = {w: [u["path"] for u in A if u["words"] == w and an4.held_out(u) == held] for w in ("YES", "NO")}
    U = sorted((u for u in A if an4.held_out(u) == held and not u["cmd"] and u["kind"] == kind and len(u["ref"]) >= 3), key=lambda u: zlib.crc32(("call" + u["id"]).encode()))[:count]
    os.makedirs("results/calls", exist_ok=True); path = f"results/calls/{which}_{TAG}{policy}_{kind}_{part}.jsonl"; U = U[part::parts]
    done = {json.loads(l)["id"] for l in open(path)} if os.path.exists(path) else set(); U = [u for u in U if u["id"] not in done]; f = open(path, "a")      # picks up where a run was cut off
    V = range(50, 54) if held else range(4)
    slots = asyncio.Semaphore(int(os.environ.get("SLOTS", 2)))         # few calls at a time: on a busy machine the second recogniser misses its deadline
    async def one(u):
        sid = zlib.crc32(f"v{V[zlib.crc32(u['spk'].encode()) % 4]}".encode()) % 904
        async with slots: r = await call(u, policy, a, b, p, known, yn, sid)
        f.write(json.dumps(r) + "\n"); f.flush()
    await asyncio.gather(*map(one, U))

async def tapes(ids):
    """tape id [id ...]: the same caller through both ways of checking, saved as clips/live-N.mp3 with the words and their times in results/calls/tapes.json"""
    import subprocess
    A = {u["id"]: u for u in an4.load()}; a, b, p, known = S.make("parakeet", 2), S.make("whisper", 2), piper(), load(); out = []
    for r in (a, b): S.run(r, np.zeros(RATE, np.float32))
    yn = {w: [u["path"] for u in A.values() if u["words"] == w and an4.held_out(u)] for w in ("YES", "NO")}
    for uid in ids:
        for policy in ("readback", "second+ask"):
            tape = []; r = await call(A[uid], policy, a, b, p, known, yn, zlib.crc32(b"v50") % 904, tape); starts = [t for t, w, _, _ in tape if w == "starts"]
            L = [dict(at=round(starts.pop(0) if w == "AGENT" else t, 2), who=w, text=x) for t, w, x, _ in tape if w != "starts"]; X = [y if w == "CALLER" else say(p, x, 100) for _, w, x, y in tape if w in ("AGENT", "CALLER")]
            S_ = [l for l in L if l["who"] != "heard"]; end = max(l["at"] + len(x) / RATE for l, x in zip(S_, X)) + 0.5; mix = np.zeros(int(end * RATE) + RATE, np.float32)
            for l, x in zip(S_, X): i = int(l["at"] * RATE); mix[i:i + len(x)] += x / (np.sqrt(np.mean(x**2)) + 1e-6) * 0.07; l["len"] = round(len(x) / RATE, 2)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", "16000", "-ac", "1", "-i", "-", "-b:a", "32k", f"clips/live-{len(out)}.mp3"], input=np.clip(mix, -1, 1).astype("<f4").tobytes(), check=True)
            r.pop("log"); out.append(dict(r, lines=L, clip=f"clips/live-{len(out)}.mp3")); print(uid, policy, r["status"], r["value"], r["sec"], *[f"\n   {l['at']:5.1f} {l['who']} {l['text']}" for l in L])
    json.dump(out, open("results/calls/tapes.json", "w"), indent=0)

SHIPPED = {"": ("",), "n0.8_": ("_missed_readback", "_missed_second"), "kroko_": ("_kroko",), "n0.8_words_": ("_words",)}      # the runs kept with this folder: results/calls_held*.json
def kept(which):
    """Every call of this kind of run: your own new ones if there are any, otherwise the ones kept with this folder."""
    if L := [json.loads(l) for g in sorted(glob.glob(f"results/calls/{which}_{TAG}[rs]e*.jsonl")) for l in open(g)]: return L
    F = [f"results/calls_{which}{n}.json" for n in SHIPPED.get(TAG, ()) if which == "held" or not n]
    return [r for f in F if os.path.exists(f) for r in json.load(open(f))] or sys.exit(f"no {which} calls of this kind here; make some with: python -m evals.calls run {which} second+ask digits 20")

def report(which):
    from evals.first_hearing import boot
    R = kept(which)
    for kind in ("letters", "digits", "mixed"):
        P = {}
        for pol in ("readback", "second+ask"):
            L = [r for r in R if r["kind"] == kind and r["policy"] == pol]; P[pol] = {r["id"]: r for r in L}
            if L: print(f"{kind:8}{pol:11} {len(L)} calls: right {sum(r['right'] for r in L)}, wrong {sum(not r['right'] and r['status'] not in ('unresolved', 'stuck') for r in L)}, "
                        f"given up {sum(r['status'] == 'unresolved' for r in L)}, stuck {sum(r['status'] == 'stuck' for r in L)}; median {np.median([r['sec'] for r in L]):.1f} s, mean {np.mean([r['sec'] for r in L]):.1f} s, slowest {max(r['sec'] for r in L):.1f} s")
        both = sorted(P["readback"].keys() & P["second+ask"].keys())
        if both: g = [(P["readback"][i]["spk"], P["readback"][i]["sec"] - P["second+ask"][i]["sec"]) for i in both]; lo, hi = boot(g); print(f"{kind:8}second+ask is {np.mean([x for _, x in g]):.1f} s shorter [{lo:.1f} to {hi:.1f}], same {len(both)} recordings")
if __name__ == "__main__":
    logging.disable(logging.WARNING)
    if sys.argv[1] == "report": report(sys.argv[2]); sys.exit()
    if sys.argv[1] == "tape": asyncio.run(tapes(sys.argv[2:])); sys.exit()
    part, parts = map(int, (sys.argv[6] if len(sys.argv) > 6 else "0/1").split("/")); asyncio.run(main(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), part, parts))
