import json, random, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary

TYPES = ["connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end", "x", None, 5]
VALS = [None, 1, "1", "human", "machine", "unknown", "answered", "busy", "billing", "1234",
        "uh", "ok", "no", "yes", "hours", "agent", "cancel", "#", "*", 0.3, [], {}, True, float("nan")]


def test_fuzz_never_crashes():
    rnd = random.Random(7)
    for _ in range(3000):
        lines, t = [], 0.0
        for _ in range(rnd.randint(0, 25)):
            t += rnd.choice([0, 0.5, 1, 3, 6, -1])
            ev = {"t": rnd.choice([t, t, t, "x", None, -1]), "type": rnd.choice(TYPES)}
            for k in ("result", "text", "conf", "digit", "status"):
                if rnd.random() < 0.4:
                    ev[k] = rnd.choice(VALS)
            s = json.dumps(ev) if rnd.random() > 0.05 else rnd.choice(["{", "", "# x", "[]", "3"])
            lines.append(s)
        r = run_call(lines)
        assert r["outcome"] in {"completed", "transferred", "transfer_failed", "verify_failed",
                                "voicemail_left", "voicemail_skipped", "abandoned", "no_answer",
                                "incomplete"}
        assert isinstance(summary(r), str)
        ts = [a["t"] for a in r["actions"]]
        assert ts == sorted(ts)
