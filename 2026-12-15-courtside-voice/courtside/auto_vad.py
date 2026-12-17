"""Noise-aware VAD choice: measure how much of the first 60 s the stock VAD calls speech; a crowd keeps it on.
If that share is above 0.5, use the gym setting (threshold 0.7, min silence 0.2 s, max segment 3 s), else stock.
Built from existing stream results (both settings already run on the same render), so no ASR is rerun.
python -m courtside.auto_vad <parser>_<system> <suffix>   e.g. snap_parakeet_hw _hw1.5
"""
from __future__ import annotations
import json, sys
from pathlib import Path
from .audio import read_wav, SR
from .score_text import ROOT
from . import asr

AUD = Path("/tmp/cv_audio")
GYM = "_vad0.7-0.2-3"
LIMIT = 0.5


def speech_share(wav: Path, seconds=60.0) -> float:
    a, _ = read_wav(wav)
    a = a[: int(seconds * SR)]
    segs = asr.vad_segments(a)
    return sum(e - s for s, e, _, _ in segs) / (len(a) / SR)


def main(tag="snap_parakeet_hw", suf="_hw1.5"):
    print("cond | game | speech share (first 60 s) | pick | call_acc stock | call_acc gym | call_acc auto")
    tot = {}
    for cond in ("clean", "gym10", "gym5", "other10", "cafe10"):
        for g in ("g1", "g2", "g3"):
            f0 = ROOT / "results/streams" / f"{tag}_{g}_{cond}{suf}.json"
            f1 = ROOT / "results/streams" / f"{tag}_{g}_{cond}{suf}{GYM}.json"
            if not (f0.exists() and f1.exists()):
                continue
            sh = speech_share(AUD / f"{g}_{cond}.wav")
            a0, a1 = json.loads(f0.read_text())["call_acc"], json.loads(f1.read_text())["call_acc"]
            pick = "gym" if sh > LIMIT else "stock"
            au = a1 if pick == "gym" else a0
            tot.setdefault(cond, []).append((a0, a1, au))
            print(f"{cond} | {g} | {sh:.2f} | {pick} | {a0:.3f} | {a1:.3f} | {au:.3f}")
    print("cond | stock | gym | auto (mean of games)")
    for c, v in tot.items():
        m = lambda i: sum(x[i] for x in v) / len(v)
        print(f"{c} | {m(0):.3f} | {m(1):.3f} | {m(2):.3f}")


if __name__ == "__main__":
    main(*sys.argv[1:3]) if len(sys.argv) > 2 else main()
