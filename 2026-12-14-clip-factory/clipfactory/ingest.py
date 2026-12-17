"""Audio -> speech segments (Silero VAD) -> text (Whisper base.en via sherpa-onnx).

Writes transcript.json: {"duration", "segments": [{"start","end","text","rms","rate"}], "timings"}.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

import numpy as np

SR = 16000
MODELS = Path("/tmp/models")


def load_audio(path: str | Path) -> np.ndarray:
    """Any ffmpeg-readable file -> float32 mono 16 kHz."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def vad_segments(x: np.ndarray, model: Path = MODELS / "silero_vad.onnx", min_silence: float = 0.15,
                 min_speech: float = 0.25, max_speech: float = 20.0, threshold: float = 0.5):
    """Return [(start_s, end_s)] speech regions. Streams the audio in 512-sample windows."""
    import sherpa_onnx

    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = str(model)
    cfg.silero_vad.threshold = threshold
    cfg.silero_vad.min_silence_duration = min_silence
    cfg.silero_vad.min_speech_duration = min_speech
    cfg.silero_vad.max_speech_duration = max_speech
    cfg.sample_rate = SR
    win = cfg.silero_vad.window_size
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=max_speech + 10)
    out = []

    def drain():
        while not vad.empty():
            s = vad.front
            out.append((s.start / SR, (s.start + len(s.samples)) / SR))
            vad.pop()

    for i in range(0, len(x), win):
        chunk = x[i:i + win]
        if len(chunk) < win:
            chunk = np.pad(chunk, (0, win - len(chunk)))
        vad.accept_waveform(chunk)
        drain()
    vad.flush()
    drain()
    return out


def merge_close(segs, max_gap: float = 0.3, max_len: float = 25.0):
    """Join speech regions split by a short pause (often a comma), so Whisper punctuates with context."""
    out = []
    for s, e in segs:
        if out and s - out[-1][1] < max_gap and e - out[-1][0] <= max_len:
            out[-1] = (out[-1][0], e)
        else:
            out.append((s, e))
    return out


def load_whisper(model_dir: Path = MODELS / "sherpa-onnx-whisper-base.en", threads: int = 4):
    import sherpa_onnx

    return sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=str(model_dir / "base.en-encoder.int8.onnx"),
        decoder=str(model_dir / "base.en-decoder.int8.onnx"),
        tokens=str(model_dir / "base.en-tokens.txt"),
        language="en", task="transcribe", num_threads=threads,
    )


_REPEAT = re.compile(r"\b(\w+)(?:\W+\1\b){4,}", re.I)


def looks_hallucinated(text: str) -> bool:
    t = text.strip()
    if not t:
        return True
    if _REPEAT.search(t):
        return True
    return t.lower().strip(" .!") in {"you", "thank you", "thanks for watching", "bye"}


def transcribe(x: np.ndarray, segs, rec, batch: int = 8):
    out = []
    for b in range(0, len(segs), batch):
        part = segs[b:b + batch]
        streams = []
        for s, e in part:
            st = rec.create_stream()
            st.accept_waveform(SR, x[int(s * SR):int(e * SR)])
            streams.append(st)
        rec.decode_streams(streams)
        for (s, e), st in zip(part, streams):
            text = st.result.text.strip()
            if looks_hallucinated(text):
                continue
            audio = x[int(s * SR):int(e * SR)]
            rms = float(np.sqrt(np.mean(audio ** 2))) if len(audio) else 0.0
            words = len(text.split())
            out.append({"start": round(s, 3), "end": round(e, 3), "text": text,
                        "rms": round(rms, 5), "rate": round(words / max(e - s, 0.1), 3)})
    return out


def run(path: str | Path, out_json: str | Path | None = None, merge_gap: float = 0.0) -> dict:
    t0 = time.perf_counter()
    x = load_audio(path)
    t1 = time.perf_counter()
    segs = vad_segments(x)
    if merge_gap > 0:
        segs = merge_close(segs, merge_gap)
    t2 = time.perf_counter()
    rec = load_whisper()
    segments = transcribe(x, segs, rec)
    t3 = time.perf_counter()
    doc = {"source": str(path), "merge_gap": merge_gap, "duration": round(len(x) / SR, 3), "segments": segments,
           "timings": {"load": round(t1 - t0, 2), "vad": round(t2 - t1, 2), "asr": round(t3 - t2, 2)}}
    if out_json:
        Path(out_json).write_text(json.dumps(doc, indent=1))
    return doc


if __name__ == "__main__":
    import sys

    d = run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None,
            float(sys.argv[3]) if len(sys.argv) > 3 else 0.0)
    print(len(d["segments"]), "segments", d["timings"])
