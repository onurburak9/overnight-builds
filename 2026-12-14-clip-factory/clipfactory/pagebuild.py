"""Build the interactive page's data: one JSON + one low-bitrate mp3 per benchmark stream.

Usage: python -m clipfactory.pagebuild BENCH_DIR SITE_DIR [A B C D] [--tr transcript_rs.json] [--results NAME] [--frozen NAME] [--edges NAME]
       python -m clipfactory.pagebuild --budget DIAG.json SITE_DIR   (only adds the review-budget curve to data/index.json)
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from . import score as S


def stream_data(transcript, truth=None, title=""):
    segs = transcript["segments"]
    wins = S.featurize(segs, S.make_windows(segs))
    keys = list(S.DEFAULT_WEIGHTS)
    d = {
        "title": title,
        "duration": transcript["duration"],
        "timings": transcript.get("timings", {}),
        "segments": [[s["start"], s["end"], s["text"]] for s in segs],
        "keys": keys,
        "weights": S.TUNED_WEIGHTS,
        "frozen_weights": S.DEFAULT_WEIGHTS,
        "text_features": S.TEXT_FEATURES,
        "windows": [[w["i"], w["j"], w["start"], w["end"]] + [w["f"][k] for k in keys] for w in wins],
    }
    if truth:
        d["labels"] = [[h["start"], h["end"]] for h in truth["highlights"]]
        d["decoys"] = [[h["start"], h["end"]] for h in truth["decoys"]]
    return d


def add_budget(site, diag_path):
    """Copy diagnose.py's recall-at-budget curve and miss kinds into the page's data/index.json."""
    diag = json.loads(Path(diag_path).read_text())
    ip = Path(site) / "data" / "index.json"
    idx = json.loads(ip.read_text())
    kinds = {}
    for st in diag["streams"].values():
        for m in st["misses"]:
            kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    idx["budget"] = {"curve": diag["budget_curve"], "miss_kinds": kinds}
    ip.write_text(json.dumps(idx, indent=1))
    return idx["budget"]


def main(argv=None):
    argv = list(argv or sys.argv[1:])
    if argv and argv[0] == "--budget":
        return add_budget(argv[2], argv[1])
    opts = {"--tr": "transcript.json", "--results": "results.json", "--frozen": None, "--edges": None}
    for flag in list(opts):
        if flag in argv:
            n = argv.index(flag)
            opts[flag] = argv[n + 1]
            del argv[n:n + 2]
    tr_name, res_name, frozen_name, edges_name = opts["--tr"], opts["--results"], opts["--frozen"], opts["--edges"]
    bench, site = Path(argv[0]), Path(argv[1])
    ids = argv[2:] or ["A", "B", "C", "D"]
    (site / "data").mkdir(parents=True, exist_ok=True)
    (site / "audio").mkdir(parents=True, exist_ok=True)
    index = []
    for sid in ids:
        tr = json.loads((bench / sid / tr_name).read_text())
        truth = json.loads((bench / sid / "truth.json").read_text())
        d = stream_data(tr, truth, truth.get("title", sid))
        (site / "data" / f"{sid}.json").write_text(json.dumps(d, separators=(",", ":")))
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(bench / sid / "stream.wav"),
                        "-ac", "1", "-codec:a", "libmp3lame", "-b:a", "24k", str(site / "audio" / f"{sid}.mp3")], check=True)
        index.append({"id": sid, "title": d["title"], "duration": d["duration"], "labels": len(d["labels"])})
    results = bench / res_name
    summary = json.loads(results.read_text())["summary"] if results.exists() else None
    frozen = None
    if frozen_name and (bench / frozen_name).exists():
        frozen = json.loads((bench / frozen_name).read_text())["summary"]
    edges = None
    if edges_name and (bench / edges_name).exists():
        edges = json.loads((bench / edges_name).read_text())["summary"]
    (site / "data" / "index.json").write_text(json.dumps({"streams": index, "summary": summary,
                                                          "summary_frozen": frozen, "summary_edges": edges}, indent=1))


if __name__ == "__main__":
    main()
