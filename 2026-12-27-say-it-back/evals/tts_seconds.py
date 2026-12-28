"""Seconds the read-back takes, fitted to real synthesised audio (Piper, one voice, normal speed)."""
import json, numpy as np
from evals.replies import tts
from sayback.flow import Capture
L = []; T = tts()
for v in ("SMITH", "PATTERSON", "RQZH4", "ABDUL", "4150231234", "15213", "VADR3107", "MCKEESROCKS"):
    for pol in ("readback", "chunks", "doubt"):
        c = Capture(policy=pol); c.value = v; c._queue = [(0, None)]
        s = {"readback": c._readback, "chunks": c._readback_part, "doubt": c._ask_next}[pol]()
        a = T.generate(s.say, sid=100, speed=1.0); L.append((len(s.say), len(a.samples) / a.sample_rate, s.say))
x, y = np.array([l[0] for l in L]), np.array([l[1] for l in L]); b, a = np.polyfit(x, y, 1)
print(a, b, "mean abs error", np.abs(a + b * x - y).mean(), y.mean()); json.dump(dict(fit=[a, b], samples=L), open("results/tts_seconds.json", "w"))
