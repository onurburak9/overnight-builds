import os, numpy as np, sherpa_onnx
M = os.environ.get("MODELS", "/tmp/models")
def make(name, threads=1, beam=False, **kw):
    if name == "parakeet":
        d = f"{M}/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8/"
        return sherpa_onnx.OfflineRecognizer.from_transducer(encoder=d+"encoder.int8.onnx", decoder=d+"decoder.int8.onnx", joiner=d+"joiner.int8.onnx",
            tokens=d+"tokens.txt", num_threads=threads, model_type="nemo_transducer", decoding_method="modified_beam_search" if beam else "greedy_search", **kw)
    if name == "whisper":
        d = f"{M}/sherpa-onnx-whisper-base.en/base.en-"
        return sherpa_onnx.OfflineRecognizer.from_whisper(encoder=d+"encoder.int8.onnx", decoder=d+"decoder.int8.onnx", tokens=d+"tokens.txt", num_threads=threads)
    if name == "nemotron":
        d = f"{M}/sherpa-onnx-nemotron-speech-streaming-en-0.6b-int8-2026-01-14/"
        return sherpa_onnx.OnlineRecognizer.from_transducer(encoder=d+"encoder.int8.onnx", decoder=d+"decoder.int8.onnx", joiner=d+"joiner.int8.onnx", tokens=d+"tokens.txt", num_threads=threads)
    if name == "kroko":
        d = f"{M}/sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06/"
        return sherpa_onnx.OnlineRecognizer.from_transducer(encoder=d+"encoder.onnx", decoder=d+"decoder.onnx", joiner=d+"joiner.onnx", tokens=d+"tokens.txt", num_threads=threads)
    raise ValueError(name)
def run(rec, x, sr=16000):
    x = np.concatenate([np.zeros(sr // 3, np.float32), x, np.zeros(sr // 2, np.float32)])
    s = rec.create_stream(); s.accept_waveform(sr, x)
    if isinstance(rec, sherpa_onnx.OnlineRecognizer):
        s.accept_waveform(sr, np.zeros(sr, np.float32)); s.input_finished()
        while rec.is_ready(s): rec.decode_stream(s)
        r = rec.get_result_all(s)
        return dict(text=r.text.strip(), tokens=list(r.tokens), ts=list(r.timestamps), lp=list(getattr(r, "ys_probs", []) or []))
    rec.decode_stream(s); r = s.result
    return dict(text=r.text.strip(), tokens=list(r.tokens), ts=list(r.timestamps), lp=list(getattr(r, "ys_log_probs", []) or []))
