"""VAD-only sweep: how many call lines get any speech segment, and how much extra (non-line) audio is passed on.

No ASR, so it is fast. python -m courtside.vad_sweep
"""
from __future__ import annotations
import json, sys
from pathlib import Path
from .audio import read_wav, SR
from .score_game import load_games
from . import asr
from .bench import assign

import os
AUD = Path(os.environ.get("CV_AUDIO", "/tmp/cv_audio"))


def main():
    games = load_games()
    print("cond | threshold | min_silence | max_speech | calls with a segment | segments | segments on no line | seconds passed to ASR")
    for cond in sys.argv[1].split(",") if len(sys.argv) > 1 else ("clean", "gym10", "gym5"):
        for th, ms, mx in ((0.5, 0.3, 8), (0.7, 0.2, 3), (0.85, 0.2, 3)):
            hit = calls = nseg = stray = 0; secs = 0.0
            for g in games:
                tl = json.loads((AUD / f"{g['game']}_timeline.json").read_text())
                a, _ = read_wav(AUD / f"{g['game']}_{cond}.wav")
                segs = asr.vad_segments(a, min_silence=ms, threshold=th, max_speech=mx)
                own = assign(segs, tl)
                got = set(own)
                nseg += len(segs); stray += sum(o is None for o in own); secs += sum(e - s for s, e, _, _ in segs)
                for i, ln in enumerate(g["lines"]):
                    if ln["label"]["kind"] != "none":
                        calls += 1; hit += i in got
            print(f"{cond} | {th} | {ms} | {mx} | {hit/calls:.0%} | {nseg} | {stray} | {secs:.0f}")


if __name__ == "__main__":
    main()
