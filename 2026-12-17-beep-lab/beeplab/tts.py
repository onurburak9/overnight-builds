"""Piper (libritts_r, many speakers) via sherpa-onnx, with a disk cache keyed by (speaker, text)."""
import hashlib, os, numpy as np, soundfile as sf
_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(_HERE, "models", "vits-piper-en_US-libritts_r-medium")
CACHE = os.path.join(_HERE, "cache", "tts")
_tts = None
_extra = {}
VOICES = {"alan": "en_GB-alan-medium", "amy": "en_US-amy-medium"}   # held-out 3 only (single-speaker models)

def _engine():
    global _tts
    if _tts is None:
        import sherpa_onnx
        cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=os.path.join(MODEL, "en_US-libritts_r-medium.onnx"),
                tokens=os.path.join(MODEL, "tokens.txt"), data_dir=os.path.join(MODEL, "espeak-ng-data")),
            num_threads=4))
        _tts = sherpa_onnx.OfflineTts(cfg)
    return _tts

def _voice(name):
    if name not in _extra:
        import sherpa_onnx
        d = os.path.join(_HERE, "models", "vits-piper-" + VOICES[name])
        cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=os.path.join(d, VOICES[name] + ".onnx"),
                tokens=os.path.join(d, "tokens.txt"), data_dir=os.path.join(d, "espeak-ng-data")), num_threads=4))
        _extra[name] = sherpa_onnx.OfflineTts(cfg)
    return _extra[name]

def say(text, speaker, speed=1.0):
    """Return (audio float32, sr). Leading/trailing silence trimmed to 30 ms."""
    os.makedirs(CACHE, exist_ok=True)
    key = hashlib.sha1(f"{speaker}|{speed}|{text}".encode()).hexdigest()[:16]
    p = os.path.join(CACHE, key + ".wav")
    if os.path.exists(p):
        x, sr = sf.read(p, dtype="float32")
        return x, sr
    if isinstance(speaker, str):
        a = _voice(speaker).generate(text, sid=0, speed=speed)
    else:
        a = _engine().generate(text, sid=int(speaker), speed=speed)
    x, sr = np.asarray(a.samples, np.float32), a.sample_rate
    e = np.abs(x) > 0.01
    if e.any():
        i0, i1 = np.argmax(e), len(e) - np.argmax(e[::-1])
        pad = int(0.03 * sr)
        x = x[max(0, i0 - pad):min(len(x), i1 + pad)]
    tmp = f"{p}.{os.getpid()}.tmp.wav"   # atomic: parallel runs may render the same phrase
    sf.write(tmp, x, sr); os.replace(tmp, p)
    return x, sr
