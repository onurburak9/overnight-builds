"""Silero VAD (sherpa-onnx) speech segments on 16 kHz far-end audio."""
import os, numpy as np
_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def segments(x, sr=16000, threshold=0.5, min_silence=0.25, min_speech=0.1):
    import sherpa_onnx
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = os.path.join(_HERE, "models", "vad.onnx")
    cfg.silero_vad.threshold = threshold
    cfg.silero_vad.min_silence_duration = min_silence
    cfg.silero_vad.min_speech_duration = min_speech
    cfg.sample_rate = sr
    v = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=120)
    w = cfg.silero_vad.window_size
    out = []
    for i in range(0, len(x) - w + 1, w):
        v.accept_waveform(x[i:i + w])
        while not v.empty():
            s = v.front; out.append((s.start / sr, (s.start + len(s.samples)) / sr)); v.pop()
    v.flush()
    while not v.empty():
        s = v.front; out.append((s.start / sr, (s.start + len(s.samples)) / sr)); v.pop()
    return out
