"""Render a benchmark script (JSON) into one long multi-voice wav plus ground truth.

Prosody (speed, loudness) and gaps are random from a seed, never from labels or "excited" flags,
so audio features cannot read the answer key.

Usage: python -m clipfactory.gen_stream SCRIPTS.json STREAM_ID OUT_DIR [--model-dir DIR] [--seed N]
"""
from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

import numpy as np
import soundfile as sf

SR_OUT = 16000
# Distinct-sounding LibriTTS-R speaker ids (picked by ear-free rule: spread across the range).
SPEAKER_IDS = [3, 120, 251, 404, 560, 712, 860]


def load_tts(model_dir: str):
    import sherpa_onnx

    d = Path(model_dir)
    cfg = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(d / "en_US-libritts_r-medium.onnx"),
                tokens=str(d / "tokens.txt"),
                data_dir=str(d / "espeak-ng-data"),
            ),
            num_threads=4,
        ),
    )
    return sherpa_onnx.OfflineTts(cfg)


def resample(x: np.ndarray, sr: int, target: int = SR_OUT) -> np.ndarray:
    if sr == target:
        return x.astype(np.float32)
    n = int(round(len(x) * target / sr))
    t_old = np.arange(len(x)) / sr
    t_new = np.arange(n) / target
    return np.interp(t_new, t_old, x).astype(np.float32)


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text.strip())
    return [s for s in parts if s.strip()] or [text]


def plan_prosody(n_lines: int, speakers: list[str], line_speakers: list[str], seed: int):
    """Per-line speed, gain and gap before the line. Depends only on the seed and who speaks."""
    rng = random.Random(seed)
    out = []
    prev = None
    for i in range(n_lines):
        sp = line_speakers[i]
        speed = rng.uniform(0.9, 1.15)
        gain = rng.uniform(0.55, 1.0)
        if i == 0:
            gap = 0.6
        elif sp == prev:
            gap = rng.uniform(0.25, 0.6)
        else:
            gap = rng.uniform(0.15, 0.9)
        out.append({"speed": round(speed, 3), "gain": round(gain, 3), "gap": round(gap, 3)})
        prev = sp
    return out


def build(stream: dict, out_dir: Path, tts, seed: int = 7) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    names = [s["name"] for s in stream["speakers"]]
    sid = {n: SPEAKER_IDS[i % len(SPEAKER_IDS)] for i, n in enumerate(names)}
    lines = stream["lines"]
    pros = plan_prosody(len(lines), names, [l["speaker"] for l in lines], seed)
    rng = np.random.default_rng(seed)
    chunks = []
    t = 0.0
    truth_lines = []
    truth_sents = []
    rng_gap = random.Random(seed + 1)
    for i, (line, p) in enumerate(zip(lines, pros)):
        gap = np.zeros(int(p["gap"] * SR_OUT), dtype=np.float32)
        chunks.append(gap)
        t += len(gap) / SR_OUT
        start = t
        sents = split_sentences(line["text"])
        for k, sent in enumerate(sents):
            if k:
                g = np.zeros(int(rng_gap.uniform(0.12, 0.4) * SR_OUT), dtype=np.float32)
                chunks.append(g)
                t += len(g) / SR_OUT
            audio = tts.generate(sent, sid=sid[line["speaker"]], speed=p["speed"])
            x = resample(np.asarray(audio.samples, dtype=np.float32), audio.sample_rate)
            # trim leading/trailing near-silence the TTS adds so truth times are tight
            nz = np.flatnonzero(np.abs(x) > 0.01)
            if len(nz):
                x = x[max(0, nz[0] - 160): nz[-1] + 160]
            x = x / (np.max(np.abs(x)) + 1e-9) * 0.8 * p["gain"]
            s0 = t
            chunks.append(x)
            t += len(x) / SR_OUT
            truth_sents.append({"line": i, "start": round(s0, 3), "end": round(t, 3), "text": sent})
        truth_lines.append({"i": i, "speaker": line["speaker"], "start": round(start, 3),
                            "end": round(t, 3), "text": line["text"]})
    y = np.concatenate(chunks + [np.zeros(SR_OUT, dtype=np.float32)])
    y = y + rng.normal(0, 0.002, size=len(y)).astype(np.float32)  # faint room noise
    sf.write(out_dir / "stream.wav", y, SR_OUT, subtype="PCM_16")

    def span(r):
        return {"start": truth_lines[r["first_line"]]["start"], "end": truth_lines[r["last_line"]]["end"],
                "first_line": r["first_line"], "last_line": r["last_line"]}

    truth = {"id": stream["id"], "title": stream.get("title", ""), "duration": round(len(y) / SR_OUT, 3),
             "seed": seed, "lines": truth_lines, "sentences": truth_sents,
             "highlights": [span(h) for h in stream["highlights"]],
             "decoys": [span(d) for d in stream.get("decoys", [])]}
    (out_dir / "truth.json").write_text(json.dumps(truth, indent=1))
    return truth


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("scripts")
    ap.add_argument("stream_id")
    ap.add_argument("out_dir")
    ap.add_argument("--model-dir", default="/tmp/models/vits-piper-en_US-libritts_r-medium")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    data = json.loads(Path(a.scripts).read_text())
    stream = next(s for s in data["streams"] if s["id"] == a.stream_id)
    truth = build(stream, Path(a.out_dir), load_tts(a.model_dir), a.seed)
    print(f"{a.stream_id}: {truth['duration']:.1f}s, {len(truth['lines'])} lines")


if __name__ == "__main__":
    main()
