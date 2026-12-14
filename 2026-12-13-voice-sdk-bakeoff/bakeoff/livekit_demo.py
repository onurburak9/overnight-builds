"""Offline LiveKit Agents 1.9.2 pipeline with fake STT/LLM/TTS and a recording audio sink.

One user turn: t0 = user "stops speaking" -> fake STT final (100 ms) -> LLM (200 ms TTFT,
5 tokens 20 ms apart) -> TTS (150 ms to first audio) -> RecordingAudioOutput.
No room, no LiveKit server, no network, no API keys.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid

from livekit import rtc
from livekit.agents import (
    DEFAULT_API_CONNECT_OPTIONS,
    APIConnectOptions,
    llm,
    stt,
    tts,
)
from livekit.agents.voice import Agent, AgentSession, io

STT_DELAY = 0.100
LLM_TTFT = 0.200
LLM_TOKENS = ["Hello", " there,", " how", " are", " you?"]
LLM_TOKEN_GAP = 0.020
TTS_TTFB = 0.150
TTS_SR = 24000
AUDIO_PER_TOKEN = 0.100  # seconds of fake audio synthesized per text token

T0: float = 0.0
marks: list[tuple[float, str]] = []


def mark(what: str) -> None:
    marks.append((time.time(), what))


USER_SPEECH_ENDED = asyncio.Event()  # set by main() at t0; fake STT reacts to it


# ---------------------------------------------------------------- fake audio input
class SilentAudioInput(io.AudioInput):
    """10 ms frames of 16 kHz silence, paced in real time (feeds the STT stream)."""

    def __init__(self) -> None:
        super().__init__(label="silent-input")
        self._closed = False

    async def __anext__(self) -> rtc.AudioFrame:
        if self._closed:
            raise StopAsyncIteration
        await asyncio.sleep(0.01)
        return rtc.AudioFrame(
            data=b"\x00\x00" * 160, sample_rate=16000, num_channels=1, samples_per_channel=160
        )

    def close(self) -> None:
        self._closed = True


# ---------------------------------------------------------------- fake STT
class FakeSTT(stt.STT):
    def __init__(self) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=False))

    async def _recognize_impl(self, buffer, *, language=None, conn_options=None):  # type: ignore[override]
        raise NotImplementedError

    def stream(self, *, language=None, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS):  # type: ignore[override]
        return FakeRecognizeStream(stt=self, conn_options=conn_options)


class FakeRecognizeStream(stt.RecognizeStream):
    async def _run(self) -> None:
        async def drain() -> None:  # consume (and ignore) pushed audio
            async for _ in self._input_ch:
                pass

        drain_task = asyncio.create_task(drain())
        try:
            waiter = asyncio.create_task(USER_SPEECH_ENDED.wait())
            done, _ = await asyncio.wait({drain_task, waiter}, return_when=asyncio.FIRST_COMPLETED)
            if waiter not in done:
                waiter.cancel()
                return
            rid = uuid.uuid4().hex
            self._event_ch.send_nowait(
                stt.SpeechEvent(type=stt.SpeechEventType.START_OF_SPEECH, request_id=rid,
                                speech_start_time=T0 - 1.0)
            )
            await asyncio.sleep(STT_DELAY)
            alt = stt.SpeechData(language="en", text="hi, how is it going", confidence=1.0)
            mark("stt: FINAL_TRANSCRIPT emitted")
            self._event_ch.send_nowait(
                stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, request_id=rid,
                                alternatives=[alt])
            )
            self._event_ch.send_nowait(
                stt.SpeechEvent(type=stt.SpeechEventType.END_OF_SPEECH, request_id=rid,
                                speech_end_time=T0)
            )
            await drain_task
        finally:
            drain_task.cancel()


# ---------------------------------------------------------------- fake LLM
class FakeLLM(llm.LLM):
    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **kwargs):  # type: ignore[override]
        return FakeLLMStream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


class FakeLLMStream(llm.LLMStream):
    async def _run(self) -> None:
        mark("llm: request started")
        rid = uuid.uuid4().hex
        await asyncio.sleep(LLM_TTFT)
        for i, tok in enumerate(LLM_TOKENS):
            if i:
                await asyncio.sleep(LLM_TOKEN_GAP)
            mark(f"llm: token {i} {tok!r}")
            self._event_ch.send_nowait(
                llm.ChatChunk(id=rid, delta=llm.ChoiceDelta(role="assistant", content=tok))
            )
        self._event_ch.send_nowait(
            llm.ChatChunk(id=rid, usage=llm.CompletionUsage(
                completion_tokens=len(LLM_TOKENS), prompt_tokens=10, total_tokens=10 + len(LLM_TOKENS)))
        )


# ---------------------------------------------------------------- fake TTS (streaming)
class FakeTTS(tts.TTS):
    def __init__(self) -> None:
        super().__init__(capabilities=tts.TTSCapabilities(streaming=True), sample_rate=TTS_SR,
                         num_channels=1)

    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):  # type: ignore[override]
        return self._synthesize_with_stream(text, conn_options=conn_options)

    def stream(self, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):  # type: ignore[override]
        return FakeSynthStream(tts=self, conn_options=conn_options)


class FakeSynthStream(tts.SynthesizeStream):
    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        output_emitter.initialize(request_id=uuid.uuid4().hex, sample_rate=TTS_SR, num_channels=1,
                                  mime_type="audio/pcm", frame_size_ms=10, stream=True)
        started = False
        chunk = b"\x00\x00" * int(TTS_SR * AUDIO_PER_TOKEN)
        async for item in self._input_ch:
            if isinstance(item, self._FlushSentinel):
                if started:
                    output_emitter.flush()
                    output_emitter.end_segment()
                    started = False
                continue
            if not started:
                started = True
                output_emitter.start_segment(segment_id=uuid.uuid4().hex)
                self._mark_started()
                mark(f"tts: first text {item!r}")
                await asyncio.sleep(TTS_TTFB)
                mark("tts: first audio pushed")
            output_emitter.push(chunk)


# ---------------------------------------------------------------- recording sink
class RecordingAudioOutput(io.AudioOutput):
    """Simulates a real-time speaker: playout finishes pushed_duration after first frame."""

    def __init__(self) -> None:
        super().__init__(label="recorder", capabilities=io.AudioOutputCapabilities(pause=False),
                         sample_rate=TTS_SR)
        self._pushed = 0.0
        self._start = 0.0
        self._task: asyncio.Task | None = None
        self._interrupted = asyncio.Event()
        self.frames: list[tuple[float, float]] = []

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        await super().capture_frame(frame)
        now = time.time()
        if not self._pushed:
            self._start = time.monotonic()
            mark("sink: first audio frame (playback_started)")
            self.on_playback_started(created_at=now)
        self.frames.append((now, frame.duration))
        self._pushed += frame.duration

    def flush(self) -> None:
        super().flush()
        if self._pushed:
            self._interrupted.clear()
            self._task = asyncio.create_task(self._playout())

    def clear_buffer(self) -> None:
        if self._pushed:
            self._interrupted.set()

    async def _playout(self) -> None:
        remaining = self._pushed - (time.monotonic() - self._start)
        try:
            await asyncio.wait_for(self._interrupted.wait(), timeout=max(0.0, remaining))
            interrupted = True
        except asyncio.TimeoutError:
            interrupted = False
        pos = min(self._pushed, time.monotonic() - self._start) if interrupted else self._pushed
        mark(f"sink: playback_finished pos={pos:.3f}s interrupted={interrupted}")
        self.on_playback_finished(playback_position=pos, interrupted=interrupted)
        self._pushed = 0.0


# ---------------------------------------------------------------- main
async def main() -> None:
    global T0
    logging.basicConfig(level=logging.WARNING)

    session = AgentSession(
        stt=FakeSTT(), llm=FakeLLM(), tts=FakeTTS(), vad=None,
        turn_handling={
            "turn_detection": "stt",
            "endpointing": {"min_delay": 0.0, "max_delay": 1.0},
            "preemptive_generation": {"enabled": False},
        },
        user_away_timeout=None, aec_warmup_duration=None,
    )
    for ev_name in ("user_state_changed", "agent_state_changed"):
        session.on(ev_name, lambda ev, n=ev_name: mark(f"event {n}: {ev.old_state}->{ev.new_state}"))
    session.on("user_input_transcribed",
               lambda ev: mark(f"event user_input_transcribed final={ev.is_final} {ev.transcript!r}"))
    session.on("conversation_item_added",
               lambda ev: mark(f"event conversation_item_added {getattr(ev.item, 'role', ev.item.type)}"))
    session.on("speech_created", lambda ev: mark(f"event speech_created source={ev.source}"))
    session.on("metrics_collected", lambda ev: mark(f"event metrics_collected {ev.metrics.type} "
        + (f"ttft={ev.metrics.ttft:.3f}" if ev.metrics.type == "llm_metrics" else
           f"ttfb={ev.metrics.ttfb:.3f}" if ev.metrics.type == "tts_metrics" else "")))

    audio_in = SilentAudioInput()
    sink = RecordingAudioOutput()
    session.input.audio = audio_in
    session.output.audio = sink

    await session.start(Agent(instructions="You are a test agent."), record=False)
    await asyncio.sleep(0.3)  # let the STT stream spin up

    T0 = time.time()
    mark("t0: user stopped speaking")
    USER_SPEECH_ENDED.set()

    # wait for the assistant message to land in history
    for _ in range(300):
        await asyncio.sleep(0.01)
        if any(getattr(i, "role", None) == "assistant" for i in session.history.items):
            break
    await asyncio.sleep(0.05)

    print("\n--- timeline (ms from t0) ---")
    for t, what in sorted(marks):
        print(f"{(t - T0) * 1000:8.1f}  {what}")
    print(f"sink frames: {len(sink.frames)}, total audio {sum(d for _, d in sink.frames):.2f}s")

    print("\n--- chat history ---")
    for item in session.history.items:
        if item.type == "message":
            m = {k: round(v, 3) for k, v in item.metrics.items() if isinstance(v, float)}
            print(f"{item.role:9s} interrupted={item.interrupted} {item.text_content!r} {m}")

    audio_in.close()
    await session.aclose()


if __name__ == "__main__":
    asyncio.run(main())
