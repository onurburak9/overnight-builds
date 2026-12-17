"""python -m clipfactory run AUDIO --out DIR [-k 8] [--mode text|all] [--video]"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from . import ingest, render, resegment, score


def page_data(transcript, windows, clips, title="", weights=None):
    """Everything the page needs to re-rank in the browser: segments, every window's features."""
    return {
        "title": title or Path(transcript["source"]).name,
        "duration": transcript["duration"],
        "segments": [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in transcript["segments"]],
        "weights": weights or score.TUNED_WEIGHTS,  # v9: the weights this run used
        "frozen_weights": score.DEFAULT_WEIGHTS,
        "text_features": score.TEXT_FEATURES,
        "audio_features": score.AUDIO_FEATURES,
        "windows": [[w["i"], w["j"], w["start"], w["end"]] + [w["f"][k] for k in score.DEFAULT_WEIGHTS] for w in windows],
        "clips": clips,
    }


def run(audio, out, k=8, mode="text", video=False, transcript_path=None, weights=None, reseg=True, check_edges=True,
        use_judge=False, noise="auto"):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    if transcript_path and not Path(transcript_path).exists():  # v9 (review fix): used to re-transcribe silently
        raise SystemExit(f"--transcript {transcript_path}: no such file")
    if transcript_path:
        tr = json.loads(Path(transcript_path).read_text())
    else:
        tr = ingest.run(audio, out / "transcript.json")
    x = None
    if reseg and not tr.get("resegmented"):
        x = ingest.load_audio(audio)
        tr = resegment.resegment(tr, x, noise_aware={"auto": "auto", "on": True, "off": False}[noise])
        (out / "transcript_rs.json").write_text(json.dumps(tr, indent=1))
    t1 = time.perf_counter()
    edge_ok = None
    if check_edges:
        from .edges import EdgeChecker
        edge_ok = EdgeChecker(tr["segments"], x if x is not None else ingest.load_audio(audio), ingest.load_whisper()).ok_after
    wins, chosen = score.rank(tr["segments"], k=k, mode=mode, weights=weights, edge_ok=edge_ok)
    if use_judge:
        from . import judge
        complete = judge.anthropic_complete()
        if complete is None:
            print("judge: skipped (needs the anthropic package, ANTHROPIC_API_KEY and CLIPFACTORY_MODEL)")
        else:
            wins, chosen = judge.rerank(tr["segments"], wins, k=k, complete=complete, edge_ok=edge_ok)
    t2 = time.perf_counter()
    meta = render.render(audio, tr["segments"], chosen, out / "clips", video=video, duration=tr.get("duration"))
    t3 = time.perf_counter()
    timings = dict(tr.get("timings", {}), score=round(t2 - t1, 2), render=round(t3 - t2, 2), total=round(t3 - t0, 2))
    eff = score.DEFAULT_WEIGHTS if weights == "frozen" else (
        score.NAMED_WEIGHTS[weights] if isinstance(weights, str) else (weights if isinstance(weights, dict) else None))
    data = page_data(tr, wins, meta, weights=eff)
    data["timings"] = timings
    (out / "page-data.json").write_text(json.dumps(data))
    return meta, timings


def main(argv=None):
    ap = argparse.ArgumentParser(prog="clipfactory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("audio")
    r.add_argument("--out", required=True)
    r.add_argument("-k", type=int, default=8)
    r.add_argument("--mode", choices=["text", "all"], default="text")
    r.add_argument("--video", action="store_true")
    r.add_argument("--transcript", help="reuse an existing transcript.json")
    r.add_argument("--weights", choices=["tuned", "ab", "structure", "frozen"], default="tuned",
                   help="tuned = signs learned on A+B plus a -0.1 housekeeping penalty (its ad-read phrases were found on held-out D; v6); "
                        "ab = the same signs with housekeeping at 0 (learned on A+B only); "
                        "structure = length + long unbroken speech, no words; frozen = the pre-benchmark defaults")
    r.add_argument("--no-resegment", action="store_true", help="keep Silero VAD's coarse segments")
    r.add_argument("--noise", choices=["auto", "on", "off"], default="auto",
                   help="noise-aware sentence splits: auto turns them on when the stream has a steady noise floor")
    r.add_argument("--judge", action="store_true", help="re-rank the top 30 with an LLM (see clipfactory/judge.py)")
    r.add_argument("--no-edge-check", action="store_true",
                   help="skip re-decoding neighbouring segments at clip edges (faster, may cut at a comma)")
    a = ap.parse_args(argv)
    meta, t = run(a.audio, a.out, a.k, a.mode, a.video, a.transcript,
                  weights=None if a.weights == "tuned" else a.weights, reseg=not a.no_resegment,
                  check_edges=not a.no_edge_check, use_judge=a.judge, noise=a.noise)
    for m in meta:
        print(f"clip{m['n']:02d} {m['start']:7.1f}-{m['end']:7.1f}s score {m['score']:.3f}  {m['text'][:70]}")
    print("timings", t)


if __name__ == "__main__":
    main()
