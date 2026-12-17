"""Render the isolated blind calls with other speakers (not the game voices) and run ASR on them.
This is the TUNING set for the ASR-robust parser; the game streams stay held out."""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
from .audio import say, mix_noise, SR
from .score_text import load_roster, ROOT
from . import asr

SPEAKERS = [40, 180, 333, 512]    # none of these speak in the games
OUT = ROOT / "results" / "calls_asr"


def make_spec(spec: str, names: list[str], hw_score: float):
    """'parakeet_hw' or 'parakeet_hw@1.0' (own hotword score) or 'parakeet_hw@1.5-Lee' (drop names from the boost list)."""
    if "@" not in spec:
        return asr.make(spec, names, hw_score=hw_score)
    sysname, rest = spec.split("@", 1)
    parts = rest.split("-")
    drop = set(parts[1:])
    return asr.make(sysname, [n for n in names if n not in drop], hw_score=float(parts[0]))


def main(systems=("whisper", "zip_hw"), conds=(("clean", None), ("gym10", 10.0)), hw_score=2.0, out="calls_asr.jsonl"):
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for l in open(ROOT / "data/blind/calls.jsonl")]
    names = [p.name for p in load_roster().players]
    recs = {s: make_spec(s, names, hw_score) for s in systems}
    rng = np.random.default_rng(7)
    res = []
    for i, r in enumerate(rows):
        sid = SPEAKERS[i % len(SPEAKERS)]
        a = say(r["text"], sid, speed=float(rng.uniform(0.95, 1.2)))
        a = a / (np.abs(a).max() + 1e-9) * 0.7
        a = np.concatenate([np.zeros(int(0.3 * SR), np.float32), a, np.zeros(int(0.3 * SR), np.float32)])
        tl = [{"start": 0.3, "end": len(a) / SR - 0.3, "chatter": False}]
        for c, snr in conds:
            x = mix_noise(a, tl, snr, seed=1000 + i) if snr else a
            for s, rec in recs.items():
                res.append({"id": r["id"], "sid": sid, "cond": c, "system": s, "ref": r["text"], "hyp": asr.decode(rec, x)[0],
                            "label": r["label"]})
    (OUT / out).write_text("\n".join(json.dumps(x) for x in res) + "\n")
    print(len(res))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", default="whisper,zip_hw")
    ap.add_argument("--hw-score", type=float, default=2.0)
    ap.add_argument("--out", default="calls_asr.jsonl")
    a = ap.parse_args()
    main(tuple(a.systems.split(",")), hw_score=a.hw_score, out=a.out)
