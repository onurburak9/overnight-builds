"""VAD segmentation + ASR systems (sherpa-onnx). Each system: name -> recognizer factory and decode(segment)."""
from __future__ import annotations
import time
from pathlib import Path
import numpy as np
import sherpa_onnx
from .audio import SR, MODELS

KEYWORDS = ["THREE", "TWO", "GOOD", "NO GOOD", "BOARD", "REBOUND", "LAYUP", "JUMPER", "FREE THROW", "ASSIST", "STEAL",
            "BLOCK", "TURNOVER", "FOUL", "SCRATCH THAT", "UNDO", "AND ONE", "MISS", "BRICK", "IN FOR"]


def vad_segments(a: np.ndarray, min_silence=0.3, min_speech=0.2, threshold=0.5, max_speech=8.0):
    """Streaming Silero VAD. Returns list of (start_s, end_s, samples, emit_s) where emit_s is when the
    segment came out of the VAD (the time the keeper could act on it)."""
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = str(MODELS / "silero_vad.onnx")
    cfg.silero_vad.min_silence_duration = min_silence
    cfg.silero_vad.min_speech_duration = min_speech
    cfg.silero_vad.threshold = threshold
    cfg.silero_vad.max_speech_duration = max_speech
    cfg.sample_rate = SR
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=600)
    win = cfg.silero_vad.window_size
    out = []
    for i in range(0, len(a), win):
        vad.accept_waveform(a[i:i + win])
        while not vad.empty():
            s = vad.front
            st = s.start / SR
            out.append((st, st + len(s.samples) / SR, np.asarray(s.samples, np.float32), (i + win) / SR))
            vad.pop()
    vad.flush()
    while not vad.empty():
        s = vad.front; st = s.start / SR
        out.append((st, st + len(s.samples) / SR, np.asarray(s.samples, np.float32), len(a) / SR))
        vad.pop()
    return out


def hotwords_file(names: list[str], path: Path, include_keywords=True, upper=True) -> Path:
    words = [n.upper() if upper else n for n in names] + ((KEYWORDS if upper else [k.lower() for k in KEYWORDS]) if include_keywords else [])
    path.write_text("\n".join(words) + "\n")
    return path


def make(system: str, names: list[str], hw_score=2.0, workdir=Path("/tmp/cv_asr")):
    workdir.mkdir(exist_ok=True)
    if system == "whisper":
        d = MODELS / "sherpa-onnx-whisper-base.en"
        return sherpa_onnx.OfflineRecognizer.from_whisper(encoder=str(d / "base.en-encoder.int8.onnx"),
                                                          decoder=str(d / "base.en-decoder.int8.onnx"),
                                                          tokens=str(d / "base.en-tokens.txt"), num_threads=2)
    if system.startswith("zip"):
        d = MODELS / "sherpa-onnx-zipformer-small-en-2023-06-26"
        kw = dict(encoder=str(d / "encoder-epoch-99-avg-1.int8.onnx"), decoder=str(d / "decoder-epoch-99-avg-1.onnx"),
                  joiner=str(d / "joiner-epoch-99-avg-1.int8.onnx"), tokens=str(d / "tokens.txt"), num_threads=2)
        if system == "zip":
            return sherpa_onnx.OfflineRecognizer.from_transducer(decoding_method="greedy_search", **kw)
        if system == "zip_beam":
            return sherpa_onnx.OfflineRecognizer.from_transducer(decoding_method="modified_beam_search", max_active_paths=4, **kw)
        hw = hotwords_file(names, workdir / f"hw_{system}.txt", include_keywords=(system == "zip_hw"))
        return sherpa_onnx.OfflineRecognizer.from_transducer(decoding_method="modified_beam_search", max_active_paths=4,
                                                             hotwords_file=str(hw), hotwords_score=hw_score,
                                                             modeling_unit="bpe", bpe_vocab=str(d / "bpe.vocab"), **kw)
    if system.startswith("parakeet"):
        d = MODELS / "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
        kw = dict(encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"),
                  joiner=str(d / "joiner.int8.onnx"), tokens=str(d / "tokens.txt"), num_threads=2, model_type="nemo_transducer")
        if system == "parakeet":
            return sherpa_onnx.OfflineRecognizer.from_transducer(decoding_method="greedy_search", **kw)
        hw = hotwords_file(names, workdir / f"hw_{system}_{abs(hash((tuple(names), hw_score)))}.txt", include_keywords=False, upper=False)
        return sherpa_onnx.OfflineRecognizer.from_transducer(decoding_method="modified_beam_search", max_active_paths=4,
                                                             hotwords_file=str(hw), hotwords_score=hw_score,
                                                             modeling_unit="bpe", bpe_vocab=str(d / "bpe.vocab"), **kw)
    if system == "whisper_small":
        d = MODELS / "sherpa-onnx-whisper-small.en"
        return sherpa_onnx.OfflineRecognizer.from_whisper(encoder=str(d / "small.en-encoder.int8.onnx"),
                                                          decoder=str(d / "small.en-decoder.int8.onnx"),
                                                          tokens=str(d / "small.en-tokens.txt"), num_threads=2)
    raise ValueError(system)


def decode(rec, samples: np.ndarray, pad=0.3) -> tuple[str, float]:
    t0 = time.perf_counter()
    s = rec.create_stream()
    z = np.zeros(int(pad * SR), np.float32)
    s.accept_waveform(SR, np.concatenate([z, samples, z]))
    rec.decode_stream(s)
    return s.result.text.strip(), time.perf_counter() - t0
