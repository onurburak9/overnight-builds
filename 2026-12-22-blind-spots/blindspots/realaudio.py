"""The same calls with real speech: Piper voices, LiveKit's Silero VAD, Whisper base.en, on the virtual clock.

Models run inside the event loop, so their compute costs no call time; Whisper's delay is stt_delay.
The agent's audio carries a second channel with word numbers. Only the scripted caller uses it (to know
what it has just heard); the checks can use Whisper's transcript of the recording instead.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import uuid
from pathlib import Path

import numpy as np
import sherpa_onnx
from livekit import rtc
from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, APIConnectionError, stt, tts
from livekit.agents.voice import io
from livekit.plugins import silero

from . import virtual_time as vt
from .agent4 import numbers
from .phone import INDEX, VOCAB, Caller, Phone, _runs
from .run import run_call

RATE = 16000
MODELS = Path(os.environ.get("SPEECH_MODELS", Path.home() / "models/x"))
CACHE = Path(os.environ.get("SPEECH_CACHE", Path.home() / "speech_cache"))
AGENT_VOICE = 3
_m: dict = {}


def _piper():
    if "tts" not in _m:
        d = MODELS / "vits-piper-en_US-libritts_r-medium"
        _m["tts"] = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=str(d / "en_US-libritts_r-medium.onnx"),
                tokens=str(d / "tokens.txt"), data_dir=str(d / "espeak-ng-data")), num_threads=1)))
    return _m["tts"]


def _whisper():
    if "stt" not in _m:
        d = MODELS / "sherpa-onnx-whisper-base.en"
        _m["stt"] = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(d / "base.en-encoder.int8.onnx"), decoder=str(d / "base.en-decoder.int8.onnx"),
            tokens=str(d / "base.en-tokens.txt"), num_threads=1)
    return _m["stt"]


def _parakeet():
    if "nemo" not in _m:
        d = MODELS / "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
        _m["nemo"] = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"), joiner=str(d / "joiner.int8.onnx"),
            tokens=str(d / "tokens.txt"), num_threads=1, model_type="nemo_transducer")
    return _m["nemo"]


EARS = {"whisper": _whisper, "parakeet": _parakeet}


def _save(path: Path, write) -> None:
    CACHE.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name(f"{path.stem}.{os.getpid()}{path.suffix}")
    write(tmp)
    tmp.replace(path)


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()


def _two(n: int) -> str:
    tens = "twenty thirty forty fifty sixty seventy eighty ninety".split()
    return _ONES[n] if n < 20 else tens[n // 10 - 2] + (f" {_ONES[n % 10]}" if n % 10 else "")


def aloud(text: str) -> str:
    """Numbers as people say them. Left to itself Piper reads 1983 as 'nineteen hundred eighty three'."""
    def year(m):
        n = int(m[0])
        if 2000 <= n < 2010:
            return "two thousand" + (f" {_ONES[n % 100]}" if n % 100 else "")
        return _two(n // 100) + (f" oh {_ONES[n % 100]}" if n % 100 < 10 else f" {_two(n % 100)}")
    text = re.sub(r"\b(?:19|20)\d\d\b", year, text)
    text = re.sub(r"\b(\d{1,2}):(\d\d)\b", lambda m: _two(int(m[1])) + (f" {_two(int(m[2]))}" if m[2] != "00" else " o'clock"), text)
    return re.sub(r"(?<=, )0(\d)\b", lambda m: f"oh {_ONES[int(m[1])]}", text)


def say(text: str, voice: int) -> np.ndarray:
    """Speech as int16 at 16 kHz, silence trimmed at both ends."""
    f = CACHE / f"say2-{hashlib.sha1(f'{voice}|{text}'.encode()).hexdigest()}.npy"
    if not f.exists():
        out = _piper().generate(text, sid=voice, speed=1.0)
        a = np.asarray(out.samples, dtype=np.float32)
        n = int(len(a) * RATE / out.sample_rate)
        k = np.hanning(9); k /= k.sum()  # a light low-pass before going from 22 to 16 kHz
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), np.convolve(a, k[::1], "same"))
        loud = np.flatnonzero(np.abs(a) > 0.004)
        a = a[max(0, loud[0] - 1200): loud[-1] + 1200] if len(loud) else a
        a = (np.clip(a / max(1e-6, np.abs(a).max()) * 0.6, -1, 1) * 32767).astype(np.int16)
        _save(f, lambda p: np.save(p, a))
    return np.load(f)


def write_down(audio: np.ndarray, ears: str = "parakeet") -> str:
    """The recogniser's text for int16 audio at 16 kHz."""
    if len(audio) < RATE * 0.1:
        return ""
    f = CACHE / f"hear-{ears}-{hashlib.sha1(audio.tobytes()).hexdigest()}.json"
    if not f.exists():
        s = EARS[ears]().create_stream()
        s.accept_waveform(RATE, np.concatenate([audio, np.zeros(RATE // 4, np.int16)]).astype(np.float32) / 32768)
        EARS[ears]().decode_stream(s)
        _save(f, lambda p: p.write_text(json.dumps(s.result.text.strip())))
    return json.loads(f.read_text())


def cough(secs: float, seed: int = 5) -> np.ndarray:
    """Two bursts of filtered noise."""
    r, n = np.random.default_rng(seed), int(secs * RATE)
    a = np.convolve(r.normal(size=n), np.hanning(12), "same")
    t = np.arange(n) / n
    env = np.exp(-((t - 0.2) / 0.1) ** 2) + 0.8 * np.exp(-((t - 0.7) / 0.12) ** 2)
    return (a / np.abs(a).max() * env * 0.6 * 32767).astype(np.int16)


class RealPhone(Phone):
    """buf holds the audio itself, so bugs that touch it still apply; ids runs alongside."""

    def __init__(self, log) -> None:
        super().__init__(log)
        self.rate, self.ids, self.recording, self.turns = RATE, bytearray(), [], []

    def queue(self, frame: rtc.AudioFrame) -> None:
        both = np.frombuffer(bytes(frame.data), np.int16).reshape(-1, 2)
        self.buf += both[:, 0].tobytes()
        self.ids += both[:, 1].tobytes()
        self.pushed += frame.duration

    def _word(self, idx: int, cut: bool = False) -> None:
        if self.cur:
            w = VOCAB[self.cur]
            full = self.cur_n >= 0.6 * self.len_of.get(self.cur, 1)
            self.words.append((self.heard_at, w, full))
            self.log.add("agent_word", word=w, full=full, t=round(self.heard_at, 3), secs=round(self.cur_n / RATE, 3))
        self.cur, self.cur_n = idx, 0

    len_of: dict[int, int] = {}

    async def run(self) -> None:
        step, loop = 0.02, asyncio.get_running_loop()
        nbytes = int(RATE * step) * 2
        while self.up:
            await asyncio.sleep(step)
            del self.ids[: len(self.ids) - len(self.buf)]
            chunk = b""
            if not self.paused and self.busy:
                chunk, ids = bytes(self.buf[:nbytes]), bytes(self.ids[:nbytes])
                del self.buf[:nbytes], self.ids[:nbytes]
                if chunk:
                    if not self.started:
                        self.started = True
                        self.on_first_frame()
                    for v, n in _runs(np.frombuffer(ids, np.int16)):
                        if v != self.cur:
                            self._word(v)
                        self.cur_n += n
                        if v:
                            self.heard_at = loop.time()
                    self.pos += len(chunk) / 2 / RATE
                if not self.buf and self.ended:
                    self._word(0)
                    played = self.pushed
                    self._reset()
                    self.on_drained(played)
            self.recording.append(np.frombuffer(chunk.ljust(nbytes, b"\0"), np.int16))

    def heard_by_recogniser(self) -> list[tuple[float, str]]:
        """The recogniser on the recording of the agent's side, one stretch of speech at a time."""
        a = np.concatenate(self.recording) if self.recording else np.zeros(1, np.int16)
        n = len(a) // 320
        live = np.flatnonzero(np.abs(a[: n * 320].reshape(n, 320)).max(1) > 300)
        out = []
        for part in np.split(live, np.flatnonzero(np.diff(live) > 40) + 1):  # gaps over 0.8 s
            if len(part):
                s = a[max(0, part[0] * 320 - 1600): part[-1] * 320 + 3200]
                out.append((round(part[0] * 0.02, 2), " ".join(write_down(x) for x in _pieces(s))))
        return out


def _pieces(a: np.ndarray, longest: float = 24.0) -> list[np.ndarray]:
    """Whisper takes 30 s at most: cut long stretches at their quietest moment."""
    if len(a) <= longest * RATE:
        return [a]
    n = len(a) // 1600
    level = np.abs(a[: n * 1600].astype(np.int32).reshape(n, 1600)).mean(1)
    lo, hi = int(n * 0.35), int(n * 0.65)
    cut = (lo + int(level[lo:hi].argmin())) * 1600 + 800
    return _pieces(a[:cut], longest) + _pieces(a[cut:], longest)


class RealMic(io.AudioInput):
    def __init__(self, noise: float = 0.0) -> None:
        super().__init__(label="mic")
        self.wave, self.r, self.noise = np.zeros(0, np.int16), np.random.default_rng(7), noise

    async def __anext__(self) -> rtc.AudioFrame:
        await asyncio.sleep(0.05)
        a = np.zeros(800, np.int16)
        a[: len(self.wave[:800])] = self.wave[:800]
        self.wave = self.wave[800:]
        a = np.clip(a + self.r.normal(0, 8 + self.noise, 800), -32768, 32767).astype(np.int16)
        return rtc.AudioFrame(a.tobytes(), RATE, 1, 800)


def words_not_digits(text: str) -> str:
    """'9.30 please' -> 'nine thirty please': what a recogniser with number formatting off would return."""
    word = {13: "one", 14: "two", 15: "three", 16: "four", 1: "one", 2: "two", 3: "three", 4: "four", 9: "nine", 10: "ten", 11: "eleven"}
    mins = {"00": "", "15": " fifteen", "30": " thirty"}
    text = numbers(text)
    text = re.sub(r"\b(\d{1,2})[:.]?(00|15|30)\b", lambda m: word.get(int(m[1]), m[1]) + mins[m[2]], text)
    if len(text.split()) < 5 and not re.search(r"\d{3}|\d(?:st|nd|rd|th)|,", text):
        text = re.sub(r"\b(\d{1,2})\b(?!\d)", lambda m: word.get(int(m[1]), m[1]), text)
    return text


class WhisperSTT(stt.STT):
    def __init__(self, delay: float, digits: bool = True, ears: str = "parakeet") -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False))
        self.delay, self.texts, self.digits, self.ears = delay, [], digits, ears

    async def _recognize_impl(self, buffer, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        f = rtc.combine_audio_frames(buffer) if isinstance(buffer, list) else buffer
        text = write_down(np.frombuffer(bytes(f.data), np.int16).copy(), self.ears)
        text = text if self.digits else words_not_digits(text)
        self.texts.append(text)
        await asyncio.sleep(self.delay)
        return stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT,
                               alternatives=[stt.SpeechData(language="en", text=text, confidence=1.0)])


class PiperTTS(tts.TTS):
    def __init__(self, ttfb: float = 0.15, fail_on: str = "") -> None:
        super().__init__(capabilities=tts.TTSCapabilities(streaming=True), sample_rate=RATE, num_channels=2)
        self.ttfb, self.fail_on = ttfb, fail_on

    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        raise NotImplementedError

    def stream(self, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        return _PiperStream(tts=self, conn_options=conn_options)


def numbered(text: str, voice: int) -> bytes:
    """Audio and word numbers side by side; words get a share of the sentence by their length."""
    a = np.concatenate([say(text, voice), np.zeros(int(RATE * 0.18), np.int16)])
    ids, words = np.zeros(len(a), np.int16), [w for w in text.split() if any(c.isalnum() for c in w)]
    weight = np.array([2.0 + len(w) for w in words])
    at = np.concatenate([[0], np.cumsum(weight) / weight.sum()]) * (len(a) - int(RATE * 0.18)) if words else [0]
    for i, w in enumerate(words):
        if w not in INDEX:
            INDEX[w] = len(VOCAB)
            VOCAB.append(w)
        s, e = int(at[i]), int(at[i + 1]) - 160
        ids[s:e] = INDEX[w]
        RealPhone.len_of[INDEX[w]] = e - s
    return np.stack([a, ids], 1).tobytes()


class _PiperStream(tts.SynthesizeStream):
    async def _run(self, out: tts.AudioEmitter) -> None:
        out.initialize(request_id=uuid.uuid4().hex, sample_rate=RATE, num_channels=2,
                       mime_type="audio/pcm", stream=True, frame_size_ms=20)
        out.start_segment(segment_id=uuid.uuid4().hex)
        first = True
        async for item in self._input_ch:
            if isinstance(item, str) and item.strip():
                self._mark_started()
                if first:
                    first = False
                    await asyncio.sleep(self._tts.ttfb)
                pcm = numbered(item.strip(), AGENT_VOICE)
                if self._tts.fail_on and self._tts.fail_on in item:
                    self._tts.fail_on = ""
                    out.push(pcm[: int(len(pcm) * 0.4) // 4 * 4])
                    out.flush()
                    await asyncio.sleep(0.1)
                    raise APIConnectionError("voice service dropped")
                out.push(pcm)
        out.flush()
        out.end_segment()


class RealCaller(Caller):
    def __init__(self, mic: RealMic, voice: int, *a, **k) -> None:
        super().__init__(*a, **k)
        self.mic, self.voice, self.said = mic, voice, []

    async def speak(self, text: str, secs: float) -> None:
        self.said.append(text)
        if text and self.said.count(text) > 3:  # nobody says the same thing a fourth time
            self.log.add("caller_gave_up")
            await self.phone.hang_up("caller")
            return
        wave = say(aloud(text), self.voice) if text else cough(secs)
        self.log.add("caller_start", text=text)
        self.mic.wave = wave
        await asyncio.sleep(len(wave) / RATE)
        self.last_spoke = asyncio.get_running_loop().time()
        self.log.add("caller_end", text=text)


def kit(voice: int, digits: bool = True, ears: str = "parakeet"):
    class Real:
        def __init__(self, log, scenario) -> None:
            self.phone, self.mic = RealPhone(log), RealMic()
            self.vad = silero.VAD.load(min_silence_duration=0.4)
            c = dict(scenario.get("caller", {}))
            self.stt, self.tts = WhisperSTT(c.pop("stt_delay", 0.25), digits, ears), PiperTTS(**scenario.get("tts", {}))
            self.caller = RealCaller(self.mic, voice, self.phone, None, None, log, scenario["rules"], **c)
    return Real


class InlineLoop(vt._VirtualTimeLoop):
    """Silero runs in a thread; on the virtual clock the call would race ahead of it. So run it inline."""

    def run_in_executor(self, executor, func, *args):
        fut = self.create_future()
        try:
            fut.set_result(func(*args))
        except BaseException as e:  # noqa: BLE001
            fut.set_exception(e)
        return fut


def run_real(scenario: dict, edits=None, voice: int = 40, seed: int = 0, version: int = 1, digits: bool = True, ears: str = "parakeet",
             limit: float = 150.0, write_heard: bool = True) -> dict:
    r = run_call(dict(scenario, limit=limit), edits, seed=seed, version=version, kit=kit(voice, digits, ears), loop_type=InlineLoop)
    k = r.pop("kit")
    r["heard_text"], r["stt_text"] = k.phone.heard_by_recogniser() if write_heard else [], k.stt.texts
    r["recording"] = np.concatenate(k.phone.recording)
    return r
