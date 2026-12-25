"""How long must a touch mark stay on a shared screen for the model to see it? Runs LiveKit's own video sampler (1 frame a second while
the user speaks, 0.3 otherwise) over the simulated turns. A 15 fps screen share; the marks fade after `life` seconds."""
import json, subprocess, sys, time as _t
from types import SimpleNamespace as NS
from pathlib import Path
from livekit.agents.voice import agent_session as A
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here / "../../agent"))
import sampler as TS
turns = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", """
import { load } from '%s/../score.js'; import { simulate } from '%s/../gen.js';
const o = []; load('./heldout.jsonl').forEach((d, i) => { for (let k = 0; k < 20; k++) { const s = simulate(d, 7919 * i + k, {}); if (s.touches.length) o.push({ a: s.times[0], z: s.times.at(-1) + .4, t: s.touches.map((x) => x.t) }); } }); process.stdout.write(JSON.stringify(o));""" % (here, here)]))
clock = [0.0]
A.time = NS(time=lambda: clock[0], **{k: getattr(_t, k) for k in ("perf_counter", "monotonic")})
TS.time = A.time
FPS = 15
def frames(turn, phase, cls=A.VoiceActivityVideoSampler, **kw):
    s, out, todo = cls(**kw), [], sorted(turn["t"])
    start = min(turn["a"], turn["t"][0]) - 4 + phase
    n = int((turn["z"] + 1.0 - start) * FPS)
    for k in range(n):
        clock[0] = 1000 + start + k / FPS
        now = start + k / FPS
        while todo and todo[0] <= now: s.touched() if cls is TS.TouchSampler else None; todo.pop(0)
        if s(None, NS(user_state="speaking" if turn["a"] + .1 <= now <= turn["z"] + .5 else "listening")): out.append(now)
    return out
def table(name, lag=0.0, lives=(0.3, 0.6, 1.0, 2.0, 3.3, None), **kw):
    F = [(t, frames(t, (i * .618) % 3.3, **kw)) for i, t in enumerate(turns)]
    for life in lives:
        seen = tot = whole = 0
        for t, f in F:
            ok = [any(x + lag <= g and (life is None or g < x + lag + life) for g in f) for x in t["t"]]
            seen += sum(ok); tot += len(ok); whole += all(ok)
        print(f"{name:34} mark stays {('until the turn ends' if life is None else f'{life} s'):20} touches in some frame {100*seen/tot:5.1f}%  turns with every touch seen {100*whole/len(F):5.1f}%")
table("LiveKit default (1 / 0.3 fps)", speaking_fps=1.0, silent_fps=0.3)
table("1 fps all the time", speaking_fps=1.0, silent_fps=1.0)
table("TouchSampler (ours)", cls=TS.TouchSampler)
table("TouchSampler, min_gap=1 (Duplex)", cls=TS.TouchSampler, min_gap=1.0)
print("when the shared screen trails the touch messages:")
for lag in (0.1, 0.2, 0.3, 0.5):
    table(f"LiveKit default, video {lag} s behind", lag, (0.6, None))
    table(f"TouchSampler, video {lag} s behind", lag, (0.6, None), cls=TS.TouchSampler)
print(len(turns), "turns,", sum(len(t["t"]) for t in turns), "touches")
