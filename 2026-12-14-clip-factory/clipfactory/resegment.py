"""Split long ASR segments into sentence-sized pieces with estimated times.

Silero VAD often keeps a whole exchange (a host's "go ahead", the story, a "wow") in one 10-20 s
segment, so clips can only start or end at those coarse edges, and the talk just before or after a
window is hidden inside it. Whisper here gives no word times, so each sentence's time is estimated
by its share of characters, then every inner boundary is snapped to the quietest 50 ms frame within
+-0.8 s of the estimate (turn gaps and breaths are quiet). A boundary only counts as a real pause
when that frame is below 5% of the segment's median frame level (tuned on stream A: 137 cuts, 2 inside a sentence); otherwise the sentence stays joined to the next.

Usage: python -m clipfactory.resegment TRANSCRIPT.json AUDIO OUT.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

SR = 16000
FRAME = 0.05
# split after . ! ? (or after a closing quote/bracket that follows one), keeping the quote with its sentence
_SPLIT = re.compile(r"(?:(?<=[.!?][\"')\]])|(?<=[.!?]))\s+(?=[\"'(]?[A-Z0-9])")


# v9.1 (second review): titles never end a sentence; dotted acronyms and a.m./p.m. end one only when the next
# piece opens like a sentence ("...5 p.m. Then we left" splits, "...the U.S. Army" doesn't)
_TITLE = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|St|Jr|Sr|vs|approx)\.$", re.I)
_ACRO = re.compile(r"\b(?:[A-Za-z]\.){2,}$")
_ABBREV = re.compile(_TITLE.pattern + "|" + _ACRO.pattern, re.I)  # kept for callers that only need "maybe"
_OPENERS = set("""then we i the it he she they you so but and and/or this that there here now when after before
well okay ok yes no oh what why how if because also anyway sharp great fine thanks my our his her their a an""".split())


def merges_after(prev: str, nxt: str) -> bool:
    """Should piece `nxt` be glued back onto `prev` (the split was after an abbreviation, not a sentence end)?"""
    if _TITLE.search(prev):
        return True
    if _ACRO.search(prev):
        first = re.sub(r"[^a-z/]", "", nxt.split()[0].lower()) if nxt.split() else ""
        return first not in _OPENERS
    return False


def sentences(text: str) -> list[str]:
    parts = [p for p in _SPLIT.split(text.strip()) if p.strip()]
    out: list[str] = []
    for p in parts:  # v9 (review fix): don't split after "Dr.", "U.S. Army", ...
        if out and merges_after(out[-1], p):
            out[-1] = out[-1] + " " + p
        else:
            out.append(p)
    return out


def frame_rms(x: np.ndarray, s: float, e: float) -> np.ndarray:
    a = x[int(s * SR):int(e * SR)]
    n = int(FRAME * SR)
    k = len(a) // n
    if k == 0:
        return np.zeros(0)
    return np.sqrt(np.mean(a[:k * n].reshape(k, n) ** 2, axis=1))


def noise_floor(x: np.ndarray, pct: float = 5.0) -> float:
    """Level of the quietest frames in the whole stream: about 0 for clean audio, the noise level when a
    fan, hiss or crowd never stops."""
    fr = frame_rms(x, 0, len(x) / SR)
    return float(np.percentile(fr, pct)) if len(fr) else 0.0


def noise_ratio(x: np.ndarray) -> float:
    """Noise floor over the median frame level: ~0 on clean audio, ~0.1-0.3 with steady noise or babble
    at 10 dB SNR. Used by noise_aware="auto"."""
    fr = frame_rms(x, 0, len(x) / SR)
    if not len(fr):
        return 0.0
    # v9 (review fix, Dec 15 3:40 AM): divide by the 90th percentile (speech level), not the median, so a
    # clean stream that is mostly pauses with a little room noise no longer reads as noisy (p5/median 0.95 -> p5/p90 0.001)
    # v9.1 (second review): with under ~10% speech, p90 lands on the noise floor too; so take the reference over
    # frames well above the floor (>= 4x p5) when there are enough of them
    p5 = float(np.percentile(fr, 5.0))
    hi = fr[fr >= 4 * p5] if p5 > 0 else fr[fr > 0]
    ref = float(np.percentile(hi if len(hi) >= 0.02 * len(fr) else fr, 90.0)) or 1e-9
    return p5 / ref


AUTO_RATIO = 0.03  # p5/p90 on stream A (Dec 15 3:40): clean 0.012, clean+2/3 pauses+room noise 0.001, pink/babble 20 dB 0.046-0.049, 10 dB 0.13


def split_segment(seg: dict, x: np.ndarray, search: float = 0.8, quiet: float = 0.05,
                  min_piece: float = 1.0, floor: float = 0.0, hold: int = 1) -> list[dict]:
    parts = sentences(seg["text"])
    if len(parts) < 2:
        return [dict(seg)]
    s0, e0 = seg["start"], seg["end"]
    fr = frame_rms(x, s0, e0)
    if len(fr) < 4:
        return [dict(seg)]
    level = float(np.median(fr)) or 1e-6
    if hold > 1:  # a real pause stays quiet for hold frames; a breath or a consonant gap does not
        # only full runs count: a run cut short by the segment end can't prove a pause (+inf there)
        fr = np.array([fr[i:i + hold].max() if i + hold <= len(fr) else np.inf for i in range(len(fr))])
    total = sum(len(p) for p in parts)
    cuts = []  # (time, ok)
    acc = 0
    for p in parts[:-1]:
        acc += len(p)
        est = s0 + (e0 - s0) * acc / total
        lo = max(0, int((est - search - s0) / FRAME))
        hi = min(len(fr), int((est + search - s0) / FRAME) + 1)
        if hi <= lo:
            cuts.append((est, False))
            continue
        k = lo + int(np.argmin(fr[lo:hi]))
        t = s0 + (k + hold / 2) * FRAME  # middle of the quiet run (hold=1: middle of the frame)
        # noise-aware (1:45 AM Dec 15): measure the dip above the stream's noise floor; floor 0 = old rule
        cuts.append((t, bool(fr[k] - floor < quiet * max(level - floor, 1e-9))))
    # build pieces, joining sentences where no quiet frame was found or a piece would be too short
    out = []
    cur_text, cur_start = parts[0], s0
    for n, (t, ok) in enumerate(cuts):
        nxt = parts[n + 1]
        prev_cut = cuts[n - 1][0] if n else s0
        if ok and t - cur_start >= min_piece and t > prev_cut and (e0 - t) >= min_piece * 0.5:
            out.append({"start": round(cur_start, 3), "end": round(t - FRAME / 2, 3), "text": cur_text})
            cur_text, cur_start = nxt, t + FRAME / 2
        else:
            cur_text = cur_text + " " + nxt
    out.append({"start": round(cur_start, 3), "end": round(e0, 3), "text": cur_text})
    for p in out:
        a = x[int(p["start"] * SR):int(p["end"] * SR)]
        p["rms"] = round(float(np.sqrt(np.mean(a ** 2))) if len(a) else 0.0, 5)
        p["rate"] = round(len(p["text"].split()) / max(p["end"] - p["start"], 0.1), 3)
        p["split_from"] = [s0, e0]
    return out


def resegment(transcript: dict, x: np.ndarray, noise_aware=False, **kw) -> dict:
    """noise_aware: False, True, or "auto" (on only when noise_ratio(x) >= AUTO_RATIO)."""
    if noise_aware == "auto":
        noise_aware = noise_ratio(x) >= AUTO_RATIO
    if noise_aware and "hold" not in kw:
        kw["hold"] = 2  # v8 (Dec 15): halves mid-sentence edges in noise for about 1 hit of 30
    if noise_aware and "floor" not in kw:
        kw["floor"] = noise_floor(x)
    segs = []
    for s in transcript["segments"]:
        segs.extend(split_segment(s, x, **kw))
    doc = dict(transcript, segments=segs, resegmented=True, noise_aware=bool(noise_aware))
    return doc


def main(argv=None):
    argv = argv or sys.argv[1:]
    from .ingest import load_audio

    tr = json.loads(Path(argv[0]).read_text())
    noise_aware = True if "--noise-aware" in argv else ("auto" if "--noise-auto" in argv else False)
    argv = [a for a in argv if a not in ("--noise-aware", "--noise-auto")]
    doc = resegment(tr, load_audio(argv[1]), noise_aware=noise_aware)
    Path(argv[2]).write_text(json.dumps(doc, indent=1))
    print(len(tr["segments"]), "->", len(doc["segments"]), "segments")


if __name__ == "__main__":
    main()
