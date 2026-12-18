"""Differential check: on the --no-huge fuzz corpus (no crashes anywhere), how often does each
build's report() text differ from the reference's? Shows behaviour the hidden suite never pins
down. Usage: python3 diff_turn_replay.py [n]"""
import glob, json, os, sys
sys.setrecursionlimit(10000)
import fuzz_turn_replay as F
F.NO_HUGE = True
HERE = os.path.dirname(os.path.abspath(__file__))
n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
corpus = list(F.logs(n))
ref = F.load(os.path.join(HERE, "reference", "turn_replay.py"))
want = [ref.report(ref.replay(lg)) for lg in corpus]
out = {}
for p in sorted(glob.glob(os.path.join(HERE, "builds_saved", "turn_replay-*", "turn_replay.py"))):
    name = os.path.basename(os.path.dirname(p)); m = F.load(p); diffs = []
    for i, lg in enumerate(corpus):
        got = m.report(m.replay(lg))
        if got != want[i]:
            diffs.append(i)
    ex = None
    if diffs:
        i = diffs[0]; got = m.report(m.replay(corpus[i])).splitlines(); w = want[i].splitlines()
        k = next((j for j in range(max(len(got), len(w))) if j >= len(got) or j >= len(w) or got[j] != w[j]), None)
        ex = {"log": corpus[i], "ref_line": w[k] if k is not None and k < len(w) else None, "build_line": got[k] if k is not None and k < len(got) else None}
    out[name] = {"logs": n, "differ": len(diffs), "first_example": ex}
    print(f"{name:24s} differs on {len(diffs):4d}/{n}" + (f"  e.g. ref={ex['ref_line']!r} build={ex['build_line']!r}" if ex else ""))
json.dump(out, open(os.path.join(HERE, "results", "diff_turn_replay.json"), "w"), indent=1)
