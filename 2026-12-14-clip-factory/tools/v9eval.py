"""v9 re-evaluation after the 3:17 AM review (Dec 15).

Same saved v5 transcripts (results/v5/X/transcript_rs.json); feature fixes (HOOK word boundaries, generic-only
invite/reaction cues). Reports, per weight set: hits per stream, held-out C+D, leave-one-stream-out, length-matched
baselines, a stream-clustered paired bootstrap vs structure-only, and boundary checks against BOTH sentences and
lines of the generator truth.

usage: python tools/v9eval.py <bench dir with A..D/{transcript_rs.json,truth.json}> <out.json>
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from clipfactory import evaluate as E, score as S, tune as T  # noqa: E402

IDS = ["A", "B", "C", "D"]
KEYS = [k for k in S.DEFAULT_WEIGHTS if k not in ("loudness", "rate")]


def picks(st, weights=None, key="score", lo=None, hi=None):
    wins = st["wins"]
    if weights is not None:
        S.score(wins, weights, "text")
    pool = [w for w in wins if (lo is None or w["end"] - w["start"] >= lo) and (hi is None or w["end"] - w["start"] <= hi)]
    return [dict(c) for c in S.pick(pool, len(st["labels"]), key=key)]


def flags(st, clips):
    return E.hits(clips, st["labels"])


def main(bench, out):
    streams = T.load(bench, IDS, "transcript_rs.json")
    truths = {sid: json.loads((Path(bench) / sid / "truth.json").read_text()) for sid in IDS}
    v6 = json.loads((ROOT / "results/v5/v6_weights.json").read_text())["weights"]
    unit_ab, aucs_ab = T.unit_weights([s for s in streams if s["id"] in "AB"], KEYS)
    sets = {"frozen (11:40 PM)": dict(S.DEFAULT_WEIGHTS), "v6 weights (housekeeping seen on D)": v6,
            "unit relearned on A+B (v9 features)": unit_ab}
    res = {"unit_ab": unit_ab, "aucs_ab": aucs_ab, "methods": {}}
    per = {}  # method -> sid -> flags
    for name, w in sets.items():
        per[name] = {}
        for st in streams:
            per[name][st["id"]] = (flags(st, picks(st, w)), picks(st, w))
    for st in streams:
        for w in st["wins"]:
            w["_b"] = w["f"]["length"] + w["f"]["sustained"]
    per["structure_only"] = {st["id"]: (flags(st, picks(st, key="_b")), picks(st, key="_b")) for st in streams}
    # length-matched baselines: only windows 25-45 s (labels average ~30 s; the factory's clips are mostly in here)
    for nm, key in (("hook_only, 25-45 s", "hook"), ("loudness_only, 25-45 s", "loudness")):
        for st in streams:
            for w in st["wins"]:
                w["_b"] = w["raw"][key]
        per[nm] = {st["id"]: (flags(st, picks(st, key="_b", lo=25, hi=45)), picks(st, key="_b", lo=25, hi=45)) for st in streams}
    # leave one stream out with unit weights
    loo = {}
    for st in streams:
        w, _ = T.unit_weights([s for s in streams if s["id"] != st["id"]], KEYS)
        c = picks(st, w)
        loo[st["id"]] = (flags(st, c), c)
        res.setdefault("loo_signs", {})[st["id"]] = {k: v for k, v in w.items() if v}
    per["leave-one-out unit"] = loo
    # random, per stream, length-matched to the structure baseline's clip durations, pooled the same way
    rnd_hits = 0
    for st in streams:
        d = [c["end"] - c["start"] for c in per["structure_only"][st["id"]][1]]
        for s in range(100):
            rnd_hits += sum(flags(st, E.random_baseline(st["wins"], d, s))) / 100
    res["random_pooled"] = round(rnd_hits / 30, 3)
    for name, d in per.items():
        tot = sum(sum(d[s][0]) for s in IDS)
        cd = sum(sum(d[s][0]) for s in "CD")
        sent = sum(E.boundary_violations(d[s][1], truths[s]["sentences"]) for s in IDS)
        line = sum(E.boundary_violations(d[s][1], truths[s]["lines"]) for s in IDS)
        dec = sum(sum(E.hits(d[s][1], truths[s]["decoys"])) for s in IDS)
        res["methods"][name] = {"all": f"{tot}/30", "CD": f"{cd}/16", "per": {s: f"{sum(d[s][0])}/{len(d[s][0])}" for s in IDS},
                                "decoys": dec, "sentence_cuts": sent, "line_cuts": line}
    # paired, stream-clustered bootstrap: resample streams, then labels within each stream
    rng = random.Random(0)
    for name in per:
        if name == "structure_only":
            continue
        diffs = []
        for _ in range(4000):
            dsum = n = 0
            for s in rng.choices(IDS, k=4):
                a, b = per[name][s][0], per["structure_only"][s][0]
                for i in rng.choices(range(len(a)), k=len(a)):
                    dsum += a[i] - b[i]
                    n += 1
            diffs.append(dsum / n)
        diffs.sort()
        res["methods"][name]["minus_structure_CI95"] = [round(diffs[100], 3), round(diffs[3899], 3)]
    Path(out).write_text(json.dumps(res, indent=1))
    for name, m in res["methods"].items():
        print(f"{name:40s} {m['all']:6s} CD {m['CD']:6s} {m['per']} decoys {m['decoys']} sent {m['sentence_cuts']} line {m['line_cuts']} "
              f"{m.get('minus_structure_CI95', '')}")
    print("random pooled", res["random_pooled"], "unit A+B", {k: v for k, v in unit_ab.items() if v})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
