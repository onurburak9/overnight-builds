"""The outside world: phone line, caller, clinic system, fake STT/VAD/TTS. Never mutated.

Audio carries its own words: every sample of a spoken word holds that word's number, so what the
caller heard is decoded from the frames that were actually played.
"""
from __future__ import annotations

import asyncio
import re
import time
import uuid

import numpy as np
from livekit import rtc
from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, APIConnectionError, stt, tts, vad
from livekit.agents.voice import io

RATE = 8000
VOCAB: list[str] = [""]
INDEX: dict[str, int] = {}


def spoken(text: str) -> list[str]:
    """How a plain TTS voice reads text: marks become words, lone dots become a pause."""
    text = text.replace("*", " asterisk ").replace("**", " asterisk asterisk ")
    out = []
    for w in text.split():
        out.append("" if not re.search(r"\w", w) else w)
    return out


def seconds(word: str) -> float:
    return 0.14 + 0.05 * min(len(word), 12) if word else 0.25


def synth(text: str) -> bytes:
    parts = []
    for w in spoken(text):
        if w and w not in INDEX:
            INDEX[w] = len(VOCAB)
            VOCAB.append(w)
        n = int(RATE * seconds(w))
        a = np.full(n, INDEX.get(w, 0), dtype=np.int16)
        a[-int(RATE * 0.02):] = 0  # gap between words
        parts.append(a.tobytes())
    return b"".join(parts)


class Log(list):
    def add(self, kind: str, **kw) -> None:
        self.append({"t": round(asyncio.get_running_loop().time(), 3), "kind": kind, **kw})
        if "t" in kw:  # a word is logged once it's over, at the moment it was last heard
            self.sort(key=lambda e: e["t"])


class Phone:
    """Real-time playout in 20 ms ticks. Records every word as it finishes playing."""

    def __init__(self, log: Log) -> None:
        self.log, self.rate = log, RATE
        self.buf = bytearray()
        self.pos = 0.0            # seconds played of the current segment
        self.pushed = 0.0
        self.ended = self.paused = self.started = False
        self.on_first_frame = self.on_drained = lambda *a: None
        self.up = True
        self.cur, self.cur_n = 0, 0
        self.heard_at = 0.0       # last time a word was playing
        self.words: list[tuple[float, str, bool]] = []
        self.closed = asyncio.Event()

    @property
    def busy(self) -> bool:
        return self.pushed > 0

    def queue(self, frame: rtc.AudioFrame) -> None:
        self.buf += bytes(frame.data)
        self.pushed += frame.duration

    def end_segment(self) -> None:
        self.ended = self.busy

    def clear(self) -> float:
        played = self.pos
        self.buf.clear()
        self._word(0, cut=True)
        self._reset()
        self.log.add("cut")
        return played

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    def _reset(self) -> None:
        self.pos = self.pushed = 0.0
        self.ended = self.started = False

    def _word(self, idx: int, cut: bool = False) -> None:
        if self.cur:
            w = VOCAB[self.cur]
            full = self.cur_n >= 0.6 * RATE * (seconds(w) - 0.02)
            self.words.append((self.heard_at, w, full))
            self.log.add("agent_word", word=w, full=full, t=round(self.heard_at, 3))
        self.cur, self.cur_n = idx, 0

    async def run(self) -> None:
        step = 0.02
        nbytes = int(RATE * step) * 2
        while self.up:
            await asyncio.sleep(step)
            if self.paused or not self.busy:
                continue
            chunk = bytes(self.buf[:nbytes])
            del self.buf[:nbytes]
            if chunk:
                if not self.started:
                    self.started = True
                    self.on_first_frame()
                for v, n in _runs(np.frombuffer(chunk, np.int16)):
                    if v != self.cur:
                        self._word(v)
                    self.cur_n += n
                    if v:
                        self.heard_at = asyncio.get_running_loop().time()
                self.pos += len(chunk) / 2 / RATE
            if not self.buf and self.ended:
                self._word(0)
                played = self.pushed
                self._reset()
                self.on_drained(played)

    async def hang_up(self, who: str = "agent") -> None:
        if self.up:
            self._word(0, cut=True)
            self.up = False
            self.log.add("hangup", who=who)
            self.closed.set()


def _runs(a: np.ndarray):
    cuts = np.flatnonzero(np.diff(a)) + 1
    for part in np.split(a, cuts):
        yield int(part[0]), len(part)


class Backend:
    """The clinic's system. It books whatever it is told, twice if asked twice."""
    SLOTS = {"Monday": [], "Tuesday": ["09:30", "14:00"], "Wednesday": ["10:15"],
             "Thursday": ["11:00", "15:30"], "Friday": ["13:00", "16:15"]}

    def __init__(self, log: Log, find_s: float = 0.4, book_s: float = 0.8, fail_first: str = "") -> None:
        self.log, self.find_s, self.book_s, self.fail = log, find_s, book_s, fail_first
        self.records: list[dict] = []

    async def _work(self, name: str, secs: float, args: dict) -> None:
        self.log.add("tool_start", name=name, args=args)
        await asyncio.sleep(secs)
        if self.fail == name:
            self.fail = ""
            self.log.add("tool_error", name=name)
            raise RuntimeError("clinic system timed out")

    async def find_slots(self, day: str) -> list[str]:
        await self._work("find_slots", self.find_s, {"day": day})
        self.log.add("tool_end", name="find_slots", result=self.SLOTS[day])
        return self.SLOTS[day]

    async def book(self, **kw) -> str:
        await self._work("book", self.book_s, kw)
        self.records.append(kw)
        code = f"K{40 + len(self.records)}"
        self.log.add("tool_end", name="book", result=code)
        return code


# ---- fake speech services ------------------------------------------------------------------------
class Mic(io.AudioInput):
    def __init__(self) -> None:
        super().__init__(label="mic")

    async def __anext__(self) -> rtc.AudioFrame:
        await asyncio.sleep(0.05)
        return rtc.AudioFrame(b"\0\0" * 800, 16000, 1, 800)


class Ears:
    """What the caller's voice does to the recognisers: (start, end, text, stt_delay)."""

    def __init__(self) -> None:
        self.vad: list[vad.VADStream] = []
        self.stt: list[stt.RecognizeStream] = []


class FakeVAD(vad.VAD):
    def __init__(self, ears: Ears, min_silence: float = 0.4) -> None:
        super().__init__(capabilities=vad.VADCapabilities(update_interval=0.05))
        self.ears, self.min_silence = ears, min_silence
        self.speaking_from: float | None = None
        self.silent_from: float = 0.0

    def stream(self) -> vad.VADStream:
        return _VADStream(self)


class _VADStream(vad.VADStream):
    async def _main_task(self) -> None:
        T = vad.VADEventType
        v: FakeVAD = self._vad  # type: ignore[assignment]
        on, t0, t1 = False, 0.0, 0.0
        while not self._input_ch.closed:
            await asyncio.sleep(0.05)
            now = time.perf_counter()
            live = v.speaking_from is not None
            if live:
                t1 = now
                if not on and now - v.speaking_from >= 0.05:
                    on, t0 = True, v.speaking_from
                    self._send(T.START_OF_SPEECH, now, t0, t1, live)
            if on:
                self._send(T.INFERENCE_DONE, now, t0, t1, live)
                if not live and now - t1 >= v.min_silence:
                    on = False
                    self._send(T.END_OF_SPEECH, now, t0, t1, live)

    def _send(self, type, now, t0, t1, live) -> None:
        self._event_ch.send_nowait(vad.VADEvent(
            type=type, samples_index=0, timestamp=now, speech_duration=t1 - t0, silence_duration=now - t1,
            speaking=live, raw_accumulated_speech=now - t0 if live else 0.0,
            raw_accumulated_silence=0.0 if live else now - t1))


class FakeSTT(stt.STT):
    def __init__(self) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=True))
        self.streams: list[_STTStream] = []

    async def _recognize_impl(self, *a, **k):
        raise NotImplementedError

    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        s = _STTStream(stt=self, conn_options=conn_options)
        self.streams.append(s)
        return s

    def emit(self, text: str, final: bool) -> None:
        for s in self.streams:
            if not s._event_ch.closed:
                s._event_ch.send_nowait(stt.SpeechEvent(
                    type=stt.SpeechEventType.FINAL_TRANSCRIPT if final else stt.SpeechEventType.INTERIM_TRANSCRIPT,
                    alternatives=[stt.SpeechData(language="en", text=text, confidence=1.0)]))


class _STTStream(stt.RecognizeStream):
    async def _run(self) -> None:
        async for _ in self._input_ch:
            pass


class FakeTTS(tts.TTS):
    """fail_on: text fragment whose first synthesis dies after 40% of its audio."""

    def __init__(self, ttfb: float = 0.15, fail_on: str = "") -> None:
        super().__init__(capabilities=tts.TTSCapabilities(streaming=True), sample_rate=RATE, num_channels=1)
        self.ttfb, self.fail_on = ttfb, fail_on

    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        raise NotImplementedError

    def stream(self, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        return _TTSStream(tts=self, conn_options=conn_options)


class _TTSStream(tts.SynthesizeStream):
    async def _run(self, out: tts.AudioEmitter) -> None:
        out.initialize(request_id=uuid.uuid4().hex, sample_rate=RATE, num_channels=1,
                       mime_type="audio/pcm", stream=True, frame_size_ms=20)
        out.start_segment(segment_id=uuid.uuid4().hex)
        first = True
        async for item in self._input_ch:
            if isinstance(item, str) and item.strip():
                self._mark_started()
                if first:
                    first = False
                    await asyncio.sleep(self._tts.ttfb)
                pcm = synth(item)
                if self._tts.fail_on and self._tts.fail_on in item:
                    self._tts.fail_on = ""
                    out.push(pcm[: int(len(pcm) * 0.4) // 2 * 2])
                    out.flush()
                    await asyncio.sleep(0.1)
                    raise APIConnectionError("voice service dropped")
                out.push(pcm)
        out.flush()
        out.end_segment()


# ---- the caller ----------------------------------------------------------------------------------
class Caller:
    """Answers what it hears. rules: dicts with
    hear (regex on agent words since the caller last spoke), say, and optionally
    during=True (barge in as soon as it's heard), once=True, wait (s after the agent stops),
    noise (s of voice-like sound with no words), then_hangup=True, parts=[(text, pause), ...].
    """

    def __init__(self, phone: Phone, v: FakeVAD, s: FakeSTT, log: Log, rules: list[dict],
                 stt_delay: float = 0.25, hello_after: float = 14.0) -> None:
        self.phone, self.vad, self.stt, self.log = phone, v, s, log
        self.rules = [dict(r) for r in rules]
        self.stt_delay, self.hello_after = stt_delay, hello_after
        self.from_word, self.hellos = 0, 0
        self.last_spoke = 0.0

    def heard(self) -> str:
        return " ".join(w for _, w, full in self.phone.words[self.from_word:] if full)

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        self.last_spoke = loop.time()  # 0 in virtual time
        while self.phone.up:
            await asyncio.sleep(0.05)
            text, quiet = self.heard(), loop.time() - max(self.phone.heard_at, self.last_spoke)
            for r in self.rules:
                if not re.search(r["hear"], text, re.I):
                    continue
                if r.get("during") or quiet >= r.get("wait", 0.7):
                    if r.get("once") or r.get("during"):
                        self.rules.remove(r)
                    await self.act(r)
                break  # the first rule that fits decides, even if it says to wait
            else:
                if quiet > self.hello_after:
                    self.hellos += 1
                    if self.hellos > 2:
                        self.log.add("caller_gave_up")
                        await self.phone.hang_up("caller")
                    else:
                        await self.act({"say": "Hello?"})

    async def act(self, r: dict) -> None:
        if not r.get("noise"):
            self.from_word = len(self.phone.words)
        if r.get("delay"):
            await asyncio.sleep(r["delay"])
        if r.get("noise"):
            await self.speak("", r["noise"])
        for text, pause in r.get("parts") or ([(r["say"], 0.0)] if r.get("say") else []):
            await self.speak(text, sum(seconds(w) for w in text.split()))
            await asyncio.sleep(pause)
        if r.get("then_hangup"):
            await asyncio.sleep(0.3)
            await self.phone.hang_up("caller")

    async def speak(self, text: str, secs: float) -> None:
        self.log.add("caller_start", text=text)
        self.vad.speaking_from = time.perf_counter()
        words = text.split()
        for i in range(len(words)):
            await asyncio.sleep(secs / len(words))
            if i == 1 and len(words) > 2:
                self.stt.emit(" ".join(words[:2]), final=False)
        if not words:
            await asyncio.sleep(secs)
        self.vad.speaking_from = None
        self.last_spoke = asyncio.get_running_loop().time()
        self.log.add("caller_end", text=text)
        if text:
            asyncio.get_running_loop().call_later(self.stt_delay, self.stt.emit, text, True)
