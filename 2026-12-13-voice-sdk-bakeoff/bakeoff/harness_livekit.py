"""LiveKit Agents 1.9.2 bake-off harness: SCRIPT through fake STT -> AgentSession -> fake LLM -> fake TTS.

No room, no server. Usage: python harness_livekit.py --profile defaults|matched|stream --runs N [--scale K]
  defaults: streaming TTS, default tts_text_transforms (filter_markdown, filter_emoji)
  matched:  non-streaming TTS (LiveKit wraps it in a sentence StreamAdapter) and no text transforms:
            waits for a sentence, like Pipecat's default
  matched_short: as matched, but the TTS is wrapped by hand in a StreamAdapter whose blingfire
            SentenceTokenizer has min_sentence_len=1, so short first sentences go out alone
  stream:   streaming TTS and no text transforms: tokens go straight to TTS
First audio = first frame reaching the custom AudioOutput for a turn.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import uuid
from importlib.metadata import version

sys.path.insert(0, os.path.dirname(__file__))
from common import SCRIPT, Delays, Turn, block_network, ideal_first_audio_ms, ms, now, write_results  # noqa: E402

from livekit import rtc  # noqa: E402
from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, APIConnectOptions, llm, stt, tokenize, tts  # noqa: E402
from livekit.agents.voice import Agent, AgentSession, io  # noqa: E402

SR = 24000


class State:
    def __init__(self, d: Delays):
        self.d = d
        self.turn_i = 0
        self.t0 = 0.0
        self.t0_wall = 0.0
        self.turns: list[Turn] = []
        self.user_done: asyncio.Queue[int] = asyncio.Queue()

    @property
    def cur(self) -> Turn:
        return self.turns[-1]


ST: State


class SilentAudioInput(io.AudioInput):
    def __init__(self) -> None:
        super().__init__(label="silent")
        self._closed = False

    async def __anext__(self) -> rtc.AudioFrame:
        if self._closed:
            raise StopAsyncIteration
        await asyncio.sleep(0.01)
        return rtc.AudioFrame(data=b"\x00\x00" * 160, sample_rate=16000, num_channels=1, samples_per_channel=160)

    def close(self) -> None:
        self._closed = True


class FakeSTT(stt.STT):
    def __init__(self) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=False))

    async def _recognize_impl(self, buffer, *, language=None, conn_options=None):  # type: ignore[override]
        raise NotImplementedError

    def stream(self, *, language=None, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS):  # type: ignore[override]
        return FakeRecognizeStream(stt=self, conn_options=conn_options)


class FakeRecognizeStream(stt.RecognizeStream):
    async def _run(self) -> None:
        async def drain() -> None:
            async for _ in self._input_ch:
                pass

        drain_task = asyncio.create_task(drain())
        try:
            while True:
                getter = asyncio.create_task(ST.user_done.get())
                done, _ = await asyncio.wait({drain_task, getter}, return_when=asyncio.FIRST_COMPLETED)
                if getter not in done:
                    getter.cancel()
                    return
                i = getter.result()
                rid = uuid.uuid4().hex
                self._event_ch.send_nowait(stt.SpeechEvent(type=stt.SpeechEventType.START_OF_SPEECH,
                                                           request_id=rid, speech_start_time=ST.t0_wall - 0.2))
                await asyncio.sleep(ST.d.stt)
                ST.cur.transcript_ms = ms(now(), ST.t0)
                alt = stt.SpeechData(language="en", text=SCRIPT[i][0], confidence=1.0)
                self._event_ch.send_nowait(stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT,
                                                           request_id=rid, alternatives=[alt]))
                self._event_ch.send_nowait(stt.SpeechEvent(type=stt.SpeechEventType.END_OF_SPEECH,
                                                           request_id=rid, speech_end_time=ST.t0_wall))
        finally:
            drain_task.cancel()


class FakeLLM(llm.LLM):
    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **kwargs):  # type: ignore[override]
        return FakeLLMStream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


class FakeLLMStream(llm.LLMStream):
    async def _run(self) -> None:
        rid = uuid.uuid4().hex
        tokens = SCRIPT[ST.turn_i][1]
        await asyncio.sleep(ST.d.llm_ttft)
        for i, tok in enumerate(tokens):
            if i:
                await asyncio.sleep(ST.d.token_gap)
            else:
                ST.cur.llm_first_token_ms = ms(now(), ST.t0)
            self._event_ch.send_nowait(llm.ChatChunk(id=rid, delta=llm.ChoiceDelta(role="assistant", content=tok)))


def _first_text(text: str) -> None:
    if ST.cur.tts_first_text_ms is None:
        ST.cur.tts_first_text_ms = ms(now(), ST.t0)
        ST.cur.extra["tts_first_text"] = text


class FakeTTS(tts.TTS):
    def __init__(self, streaming: bool) -> None:
        super().__init__(capabilities=tts.TTSCapabilities(streaming=streaming), sample_rate=SR, num_channels=1)

    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):  # type: ignore[override]
        return FakeChunked(tts=self, input_text=text, conn_options=conn_options)

    def stream(self, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):  # type: ignore[override]
        return FakeSynthStream(tts=self, conn_options=conn_options)


class FakeChunked(tts.ChunkedStream):
    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        output_emitter.initialize(request_id=uuid.uuid4().hex, sample_rate=SR, num_channels=1,
                                  mime_type="audio/pcm", frame_size_ms=10)
        _first_text(self.input_text)
        await asyncio.sleep(ST.d.tts_ttfb)
        n = max(1, len(self.input_text.split()))
        output_emitter.push(b"\x00\x00" * int(SR * ST.d.audio_per_token * n))
        output_emitter.flush()


class FakeSynthStream(tts.SynthesizeStream):
    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        output_emitter.initialize(request_id=uuid.uuid4().hex, sample_rate=SR, num_channels=1,
                                  mime_type="audio/pcm", frame_size_ms=10, stream=True)
        started = False
        chunk = b"\x00\x00" * int(SR * ST.d.audio_per_token)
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
                _first_text(item)
                await asyncio.sleep(ST.d.tts_ttfb)
            output_emitter.push(chunk)


class RecordingAudioOutput(io.AudioOutput):
    """Real-time speaker stand-in: playout ends pushed-duration after the first frame."""

    def __init__(self) -> None:
        super().__init__(label="recorder", capabilities=io.AudioOutputCapabilities(pause=False), sample_rate=SR)
        self._pushed = 0.0
        self._start = 0.0
        self._interrupted = asyncio.Event()
        self._task: asyncio.Task | None = None

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        await super().capture_frame(frame)
        if not self._pushed:
            self._start = now()
            if ST.cur.first_audio_ms is None:
                ST.cur.first_audio_ms = ms(self._start, ST.t0)
            self.on_playback_started(created_at=__import__("time").time())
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
        remaining = self._pushed - (now() - self._start)
        try:
            await asyncio.wait_for(self._interrupted.wait(), timeout=max(0.0, remaining))
            interrupted = True
        except asyncio.TimeoutError:
            interrupted = False
        pos = min(self._pushed, now() - self._start) if interrupted else self._pushed
        self._pushed = 0.0
        self.on_playback_finished(playback_position=pos, interrupted=interrupted)


def assistant_count(session) -> int:
    return sum(1 for i in session.history.items if i.type == "message" and i.role == "assistant")


async def one_run(d: Delays, profile: str, speech_s: float = 0.2):
    global ST
    ST = State(d)
    kw = {}
    if profile in ("matched", "matched_short", "stream"):
        kw["tts_text_transforms"] = None
    if profile == "matched_short":
        the_tts = tts.StreamAdapter(tts=FakeTTS(streaming=False), sentence_tokenizer=tokenize.blingfire.SentenceTokenizer(
            retain_format=True, min_sentence_len=1))
    else:
        the_tts = FakeTTS(streaming=profile not in ("matched",))
    session = AgentSession(
        stt=FakeSTT(), llm=FakeLLM(), tts=the_tts, vad=None,
        turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.0, "max_delay": 1.0},
                       "preemptive_generation": {"enabled": False}},
        user_away_timeout=None, aec_warmup_duration=None, **kw)
    audio_in, sink = SilentAudioInput(), RecordingAudioOutput()
    session.input.audio, session.output.audio = audio_in, sink
    await session.start(Agent(instructions="test"), record=False)
    await asyncio.sleep(0.3)
    for i in range(len(SCRIPT)):
        ST.turn_i = i
        ST.turns.append(Turn(index=i))
        before = assistant_count(session)
        await asyncio.sleep(speech_s)
        ST.t0, ST.t0_wall = now(), __import__("time").time()
        ST.user_done.put_nowait(i)
        for _ in range(1000):
            await asyncio.sleep(0.005)
            if assistant_count(session) > before:
                break
        else:
            raise TimeoutError(f"turn {i} got no reply")
        await asyncio.sleep(0.05)
    hist = [(m.role, m.text_content, m.interrupted) for m in session.history.items if m.type == "message"]
    audio_in.close()
    await session.aclose()
    return ST.turns, hist


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="defaults", choices=["defaults", "matched", "matched_short", "stream"])
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out")
    a = ap.parse_args()
    logging.basicConfig(level=logging.ERROR)
    block_network()
    d = Delays().scaled(a.scale)
    runs, hist = [], None
    for _ in range(a.runs):
        turns, hist = asyncio.run(one_run(d, a.profile))
        runs.append(turns)
    if a.profile in ("matched", "matched_short"):
        ideal = lambda i: ideal_first_audio_ms(d, SCRIPT[i][1], wait_for_sentence=True)  # noqa: E731
    else:
        # defaults: the text filter's one-token hold is counted as mode wait (lookahead 1 below),
        # the same way Pipecat's sentence lookahead is, so the ideal is plain streaming (review 2 M4).
        ideal = lambda i: ideal_first_audio_ms(d, SCRIPT[i][1], wait_for_sentence=False)  # noqa: E731
    out = a.out or f"results/livekit_{a.profile}.json"
    # matched*: BufferedSentenceStream waits for the next sentence to start (1 token);
    # defaults: the text filter holds one token before passing text on.
    look = 1 if a.profile in ("matched", "matched_short", "defaults") else 0
    r = write_results(out, "livekit-agents", version("livekit-agents"), a.profile, d, runs, ideal,
                      lookahead_tokens=look)
    print(f"livekit {a.profile}: first audio median {r['first_audio_ms']['median']} p90 {r['first_audio_ms']['p90']}"
          f" ideal median {r['ideal_first_audio_ms']['median']} overhead median {r['overhead_ms']['median']}"
          f" p90 {r['overhead_ms']['p90']} | mode wait {r['mode_wait_ms']['median']} framework {r['framework_ms']['median']}"
          f" p90 {r['framework_ms']['p90']}; history msgs {len(hist)}")


if __name__ == "__main__":
    main()
