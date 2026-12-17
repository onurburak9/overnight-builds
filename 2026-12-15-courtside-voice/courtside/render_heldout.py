"""Held-out render (3:17 run): the same three blind games read by NEW Piper voices, NEW chatter voices and NEW
noise files/seeds, none used for any tuning. The pipeline (parser v2, snap2, VAD rule, auto LIMIT, boost 1.5, loop
guard, tight push-to-talk) was frozen before this render was made. Writes /tmp/cv_heldout; run bench with
CV_AUDIO=/tmp/cv_heldout CV_STREAMS=streams_heldout."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from .audio import render_game, mix_noise, write_wav, SR
from .score_game import load_games

OUT = Path("/tmp/cv_heldout")
USED = {14, 92, 403, 5, 33, 120, 250, 600, 777}
_rng = np.random.default_rng(20261216)
_pool = [s for s in _rng.permutation(904).tolist() if s not in USED]
KEEPERS = {"g1": _pool[0], "g2": _pool[1], "g3": _pool[2]}
CHATTER = _pool[3:9]
CONDS = {"hclean": (None, None), "hbabble10": (10.0, "held"), "hbabble5": (5.0, "held"), "htest10": (10.0, "held_test")}


def main():
    OUT.mkdir(exist_ok=True)
    print("keepers", KEEPERS, "chatter", CHATTER)
    for gi, g in enumerate(load_games()):
        a, tl = render_game(g["lines"], KEEPERS[g["game"]], CHATTER, seed=900 + gi)
        (OUT / f"{g['game']}_timeline.json").write_text(json.dumps(tl))
        for c, (snr, kind) in CONDS.items():
            write_wav(OUT / f"{g['game']}_{c}.wav", mix_noise(a, tl, snr, seed=950 + gi, kind=kind) if snr else a)
        print(g["game"], round(len(a) / SR, 1), "s")


if __name__ == "__main__":
    main()
