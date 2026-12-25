"""python handoff_real_voice.py: which short remarks cancel the handoff when spoken by a real voice and heard by LiveKit's Silero voice detection?
The caller speaks 1 s into the announcement. Simulated clock, Piper voices, Parakeet recogniser. Writes handoff_real_voice.json."""
import json, logging
from concurrent.futures import ProcessPoolExecutor
SAYS = ["Mm-hmm.", "Okay.", "Thanks.", "Okay, thanks.", "Great, thank you so much."]
VOICES = [0, 75, 100, 125, 150, 200, 250, 300]


def one(a):
    logging.disable(logging.CRITICAL)
    import handoff_with_audio as h
    from blindspots import pipeline
    from blindspots.realaudio import RATE, InlineLoop, kit, say
    from blindspots.run import run_call, timeline
    text, voice, fix = a
    h.DONE.clear()
    rules = [{"hear": "putting you", "say": text, "during": True, "delay": 0.5, "once": True},
             {"hear": "Front desk", "say": "I have a question about my bill.", "once": True}, {"hear": "Billing, how", "say": "Goodbye.", "once": True, "then_hangup": True}]
    r = run_call({"rules": rules, "limit": 40.0}, mods={"Agent": h.desk(h.WAYS[1 if fix else 0], 1.0), "pipeline": pipeline}, kit=kit(voice, True, "parakeet"), loop_type=InlineLoop)
    return dict(says=text, voice=voice, fix=fix, secs=round(len(say(text, voice)) / RATE, 2), handed_over="billing" in h.DONE,
                output=[x["text"] for x in r["history"] if x["type"] == "output"], lines=[f"{t:.1f} {w}: {x}" for t, w, x in timeline(r)])


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex: out = list(ex.map(one, [(s, v, f) for s in SAYS for f in (False, True) for v in VOICES]))
    json.dump(out, open("handoff_real_voice.json", "w"), indent=1)
    for s in SAYS:
        for f in (False, True):
            x = [o for o in out if o["says"] == s and o["fix"] == f]
            print(f"{s:28}{'disallow' if f else 'plain':9} reached billing {sum(o['handed_over'] for o in x)} of {len(x)}; refused {sum(any('interrupted' in t for t in o['output']) for o in x)}; no tool {sum(not o['output'] for o in x)}; lengths {min(o['secs'] for o in x)}-{max(o['secs'] for o in x)} s")
    print(*out[24]["lines"], sep="\n")
