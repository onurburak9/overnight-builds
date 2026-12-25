"""python voices_clean.py VOICE...: which synthetic voices get the clean agent (version 1, number formatting off) through every
call the turn-taking bugs use? Only those can show a planted bug's effect. Writes voices_clean.json."""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
from real_bugs import PAIRS, one
if __name__ == "__main__":
    calls = sorted({n for v in PAIRS.values() for n in v}); vs = [int(x) for x in sys.argv[1:]]
    with ProcessPoolExecutor(4) as ex: out = list(ex.map(one, [("clean", n, v) for v in vs for n in calls]))
    old = json.load(open("voices_clean.json")) if os.path.exists("voices_clean.json") else {}
    for v in vs:
        old[str(v)] = {o["call"]: {k: x for k, x in o["found"].items() if x} for o in out if o["voice"] == v}
        print(v, {k: x for k, x in old[str(v)].items() if x} or "all right")
    json.dump(old, open("voices_clean.json", "w"), indent=1)
    for o in out:
        if any(o["found"].values()): print(o["voice"], o["call"], o["stt"])
