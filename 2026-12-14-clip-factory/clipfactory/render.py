"""Cut chosen clips: wav (with short fades) + srt per clip, and clips.json.

Optional vertical 9:16 mp4 with burned captions (--video), a stretch goal.
"""
from __future__ import annotations

import re
import json
import subprocess
from pathlib import Path


def fmt_ts(t: float) -> str:
    t = max(t, 0.0)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def split_caption(text: str, max_words: int = 7):
    w = text.split()
    return [" ".join(w[i:i + max_words]) for i in range(0, len(w), max_words)] or [""]


def clip_srt(clip, segments) -> str:
    """Captions for the segments inside the clip, timed relative to the clip start.

    Each segment's text is split into short cues spread evenly over the segment (we have segment
    timings, not word timings).
    """
    cues = []
    for s in segments[clip["i"]:clip["j"] + 1]:
        parts = split_caption(s["text"])
        dur = (s["end"] - s["start"]) / len(parts)
        for k, p in enumerate(parts):
            a = s["start"] + k * dur - clip["start"]
            cues.append((a, a + dur, p))
    return "\n".join(f"{n}\n{fmt_ts(a)} --> {fmt_ts(b)}\n{t}\n" for n, (a, b, t) in enumerate(cues, 1))


def ffmpeg_cut_cmd(src, start, end, dst, fade=0.08):
    dur = end - start
    return ["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
            "-af", f"afade=t=in:d={fade},afade=t=out:st={max(dur - fade, 0):.3f}:d={fade}",
            "-ac", "1", "-ar", "16000", str(dst)]


def ffmpeg_mp3_cmd(src, dst):
    return ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-codec:a", "libmp3lame", "-b:a", "48k", str(dst)]


def ffmpeg_vertical_cmd(wav, srt, dst, title=""):
    """720x1280 mp4: dark background, a teal waveform in the middle, burned-in captions.
    Clip audio peaks near 0.1, so it is boosted (volume=8) before showwaves only (the audio track is untouched);
    showwaves draws on a transparent background, so a plain overlay works (no colorkey)."""
    # v9 (review fix): the filter graph breaks on ' : , [ ] in a path, so the caller runs ffmpeg in the srt's
    # folder and only the file name (clipNN.srt) goes into the filter
    vf = f"subtitles={Path(srt).name}:force_style='Alignment=2,FontSize=18,MarginV=60,Outline=2'"
    return ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x101418:s=720x1280:r=24",
            "-i", str(wav), "-filter_complex",
            "[1:a]volume=8,showwaves=s=720x240:mode=cline:draw=full:colors=0x5fd4c4:rate=24,format=rgba[w];"
            f"[0:v][w]overlay=0:520:shortest=1,{vf}[v]", "-map", "[v]", "-map", "1:a", "-shortest",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dst)]


def render(src, segments, clips, out_dir, video=False, mp3=True, duration=None):
    out = Path(out_dir)
    if duration is not None:  # v9 (review fix): a window can end up to ~0.15 s past the audio; say what the file holds
        clips = [dict(c, end=min(c["end"], duration)) for c in clips]
    out.mkdir(parents=True, exist_ok=True)
    meta = []
    for n, c in enumerate(clips, 1):
        stem = f"clip{n:02d}"
        wav = out / f"{stem}.wav"
        subprocess.run(ffmpeg_cut_cmd(src, c["start"], c["end"], wav), check=True)
        srt = out / f"{stem}.srt"
        srt.write_text(clip_srt(c, segments))
        files = {"wav": wav.name, "srt": srt.name}
        if mp3:
            subprocess.run(ffmpeg_mp3_cmd(wav, out / f"{stem}.mp3"), check=True)
            files["mp3"] = f"{stem}.mp3"
        if video:
            subprocess.run(ffmpeg_vertical_cmd(wav.resolve(), srt, (out / f"{stem}.mp4").resolve()), check=True, cwd=srt.parent)
            files["mp4"] = f"{stem}.mp4"
        text = " ".join(s["text"] for s in segments[c["i"]:c["j"] + 1])
        meta.append({"n": n, "start": c["start"], "end": c["end"], "score": c.get("score"),
                     "f": c.get("f"), "text": text, "files": files})
    (out / "clips.json").write_text(json.dumps(meta, indent=1))
    return meta
