"""Audio helpers: TTS rendering of game scripts, resampling, noise mixing, wav io."""
from __future__ import annotations
import json, wave
from pathlib import Path
import numpy as np

MODELS = Path("/tmp/models")
SR = 16000


def read_wav(path) -> tuple[np.ndarray, int]:
    with wave.open(str(path)) as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
    if ch > 1:
        a = a.reshape(-1, ch).mean(1)
    return a, sr


def write_wav(path, a: np.ndarray, sr=SR):
    a = np.clip(a, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


def resample(a: np.ndarray, sr_in: int, sr_out: int = SR) -> np.ndarray:
    if sr_in == sr_out:
        return a
    n = int(round(len(a) * sr_out / sr_in))
    x = np.linspace(0, len(a) - 1, n)
    # light low-pass before decimation (moving average over the ratio)
    k = max(1, int(round(sr_in / sr_out)))
    if k > 1:
        a = np.convolve(a, np.ones(k) / k, mode="same")
    return np.interp(x, np.arange(len(a)), a).astype(np.float32)


_tts = None


def tts():
    global _tts
    if _tts is None:
        import sherpa_onnx
        m = MODELS / "vits-piper-en_US-libritts_r-medium"
        c = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=str(m / "en_US-libritts_r-medium.onnx"),
                                                      tokens=str(m / "tokens.txt"), data_dir=str(m / "espeak-ng-data")),
            num_threads=4))
        _tts = sherpa_onnx.OfflineTts(c)
    return _tts


def say(text: str, sid: int, speed: float = 1.0) -> np.ndarray:
    a = tts().generate(text, sid=sid, speed=speed)
    return resample(np.asarray(a.samples, dtype=np.float32), a.sample_rate)


def render_game(lines, keeper_sid: int, chatter_sids: list[int], seed: int):
    """Continuous stream: 0.5 s lead, then per line gap_s of silence and the line. Returns audio and timeline."""
    rng = np.random.default_rng(seed)
    parts = [np.zeros(int(0.5 * SR), np.float32)]
    t = 0.5
    timeline = []
    for i, ln in enumerate(lines):
        gap = float(ln.get("gap_s", 2))
        parts.append(np.zeros(int(gap * SR), np.float32)); t += gap
        chatter = ln["label"]["kind"] == "none"
        sid = int(rng.choice(chatter_sids)) if chatter else keeper_sid
        a = say(ln["text"], sid, speed=float(rng.uniform(0.95, 1.2)))
        a = a / (np.abs(a).max() + 1e-9) * (0.35 if chatter else 0.7)
        parts.append(a)
        timeline.append({"i": i, "start": round(t, 3), "end": round(t + len(a) / SR, 3), "chatter": chatter, "sid": sid})
        t += len(a) / SR
    parts.append(np.zeros(int(1.0 * SR), np.float32))
    return np.concatenate(parts), timeline


def ball_bounces(n: int, rng, rate=1.5) -> np.ndarray:
    """Synthetic gym impulses: dribble thumps and short sneaker squeaks."""
    out = np.zeros(n, np.float32)
    t = 0
    while True:
        t += int(rng.exponential(SR / rate))
        if t >= n:
            break
        if rng.random() < 0.75:   # thump: damped 90-160 Hz
            L = int(0.12 * SR); tt = np.arange(L) / SR
            s = np.sin(2 * np.pi * rng.uniform(90, 160) * tt) * np.exp(-tt * 35) * rng.uniform(0.5, 1)
        else:                     # squeak: chirp 1.5-3 kHz
            L = int(rng.uniform(0.05, 0.15) * SR); tt = np.arange(L) / SR
            f = rng.uniform(1500, 3000)
            s = np.sin(2 * np.pi * (f * tt + 3000 * tt ** 2)) * np.hanning(L) * rng.uniform(0.2, 0.5)
        e = min(n, t + len(s)); out[t:e] += s[: e - t]
    return out


def mix_noise(speech: np.ndarray, timeline, snr_db: float, seed: int, kind="gym") -> np.ndarray:
    """Add MS-SNSD babble/cafe (looped from a random offset) plus bounces at snr_db relative to keeper speech RMS."""
    if snr_db is None:
        return speech
    rng = np.random.default_rng(seed)
    src = {"gym": "noise_train_Babble_1.wav", "cafe": "noise_train_Cafe_1.wav", "test": "noise_test_Babble_1.wav",
           # held-out noise (3:17 run), never used for any tuning
           "held": "noise_train_Babble_2.wav", "held_test": "noise_test_Babble_2.wav"}[kind]
    nz, sr = read_wav(MODELS / "noise" / src)
    nz = resample(nz, sr)
    off = int(rng.integers(0, len(nz)))
    reps = int(np.ceil((len(speech) + off) / len(nz))) + 1
    nz = np.tile(nz, reps)[off: off + len(speech)]
    nz = nz / (np.sqrt(np.mean(nz ** 2)) + 1e-9)
    b = ball_bounces(len(speech), rng)
    b = b / (np.sqrt(np.mean(b ** 2)) + 1e-9)
    noise = nz + 0.5 * b
    noise /= np.sqrt(np.mean(noise ** 2)) + 1e-9
    mask = np.zeros(len(speech), bool)
    for seg in timeline:
        if not seg["chatter"]:
            mask[int(seg["start"] * SR): int(seg["end"] * SR)] = True
    act = speech[mask]
    rms = np.sqrt(np.mean(act ** 2)) if act.size else 0.1
    return speech + noise * rms / (10 ** (snr_db / 20))
