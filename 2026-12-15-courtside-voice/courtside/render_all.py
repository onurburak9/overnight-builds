"""Render the blind games to wav streams in several conditions. Deterministic given seeds."""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
from .audio import render_game, mix_noise, write_wav, SR
from .score_game import load_games
from .score_text import ROOT

OUT = Path("/tmp/cv_audio")
KEEPERS = {"g1": 14, "g2": 92, "g3": 403}   # three different Piper speakers, chosen once, before any scoring
CHATTER = [5, 33, 120, 250, 600, 777]
CONDS = {"clean": (None, "gym"), "gym10": (10.0, "gym"), "gym5": (5.0, "gym"),
         # added after the VAD sweep on gym10/gym5, to check the chosen VAD setting on noise it was not picked on
         "other10": (10.0, "test"), "cafe10": (10.0, "cafe")}


def main():
    OUT.mkdir(exist_ok=True)
    for gi, g in enumerate(load_games()):
        a, tl = render_game(g["lines"], KEEPERS[g["game"]], CHATTER, seed=100 + gi)
        (OUT / f"{g['game']}_timeline.json").write_text(json.dumps(tl))
        for c, (snr, kind) in CONDS.items():
            write_wav(OUT / f"{g['game']}_{c}.wav", mix_noise(a, tl, snr, seed=200 + gi, kind=kind) if snr else a)
        print(g["game"], round(len(a) / SR, 1), "s")


if __name__ == "__main__":
    main()
