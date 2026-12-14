"""Offline Pipecat 1.18 timing demo: fake STT -> user aggregator -> fake LLM -> fake TTS -> sink."""

import asyncio
import sys
import time

from loguru import logger

from pipecat.frames.frames import (
    EndFrame,
    InterruptionFrame,
    Frame,
    LLMContextFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    MetricsFrame,
    ProposedUserStartedSpeakingFrame,
    ProposedUserStoppedSpeakingFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
    TTSTextFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.llm_service import LLMService
from pipecat.services.settings import LLMSettings, STTSettings, TTSSettings
from pipecat.services.stt_service import STTService
from pipecat.services.tts_service import TextAggregationMode, TTSService
from pipecat.turns.user_turn_strategies import ExternalUserTurnStrategies
from pipecat.utils.time import time_now_iso8601
from pipecat.workers.runner import WorkerRunner

logger.remove()
logger.add(sys.stderr, level="WARNING")

BARGE_IN = "--barge-in" in sys.argv
T0 = time.perf_counter()
events: list[tuple[float, str]] = []


def mark(what: str):
    events.append(((time.perf_counter() - T0) * 1000, what))


class FakeSTT(STTService):
    """Emits a finalized TranscriptionFrame 100 ms after the user's speech ends."""

    def __init__(self, text: str, delay: float = 0.1, **kw):
        super().__init__(
            ttfs_p99_latency=delay, settings=STTSettings(model=None, language=None), **kw
        )
        self._text, self._delay = text, delay

    async def run_stt(self, audio: bytes):  # no real audio in this demo
        yield None

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)  # base forwards the frame
        if isinstance(frame, ProposedUserStoppedSpeakingFrame):
            self.create_task(self._emit(), "fake_stt_emit")

    async def _emit(self):
        await asyncio.sleep(self._delay)
        await self.push_frame(
            TranscriptionFrame(self._text, user_id="u", timestamp=time_now_iso8601(), finalized=True)
        )


class FakeLLM(LLMService):
    """Streams N tokens: first after `ttft`, then every `gap` seconds."""

    def __init__(self, tokens, ttft=0.2, gap=0.02, **kw):
        settings = LLMSettings(
            model=None, temperature=None, max_tokens=None, top_p=None, top_k=None,
            frequency_penalty=None, presence_penalty=None, seed=None,
            filter_incomplete_user_turns=None, user_turn_completion_config=None,
        )
        super().__init__(settings=settings, **kw)
        self._tokens, self._ttft, self._gap = tokens, ttft, gap

    def can_generate_metrics(self) -> bool:
        return True

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)  # base does NOT forward frames
        if isinstance(frame, LLMContextFrame):
            await self.push_frame(LLMFullResponseStartFrame())
            await self.start_processing_metrics()
            await self.start_ttfb_metrics()
            try:
                await asyncio.sleep(self._ttft)
                for i, tok in enumerate(self._tokens):
                    if i:
                        await asyncio.sleep(self._gap)
                    else:
                        await self.stop_ttfb_metrics()
                    await self._push_llm_text(tok)
            finally:
                await self.stop_processing_metrics()
                await self.push_frame(LLMFullResponseEndFrame())
        else:
            await self.push_frame(frame, direction)


class FakeTTS(TTSService):
    """Returns 100 ms of silence per text chunk after `delay`."""

    def __init__(self, delay=0.15, **kw):
        super().__init__(
            sample_rate=24000,
            push_start_frame=True,
            push_stop_frames=True,
            settings=TTSSettings(model=None, voice=None, language=None),
            **kw,
        )
        self._delay = delay

    def can_generate_metrics(self) -> bool:
        return True

    async def run_tts(self, text: str, context_id: str):
        # base class starts TTFB (push_start_frame=True) and stops it on first audio chunk
        await asyncio.sleep(self._delay)
        yield TTSAudioRawFrame(b"\x00\x00" * 2400, self.sample_rate, 1, context_id=context_id)


class Recorder(FrameProcessor):
    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if direction == FrameDirection.DOWNSTREAM:
            if isinstance(frame, TranscriptionFrame):
                mark(f"sink: TranscriptionFrame {frame.text!r}")
            elif isinstance(frame, LLMTextFrame):
                mark(f"sink: LLMTextFrame {frame.text!r}")
            elif isinstance(frame, TTSTextFrame):
                mark(f"sink: TTSTextFrame {frame.text!r}")
            elif isinstance(frame, TTSAudioRawFrame):
                mark(f"sink: TTSAudioRawFrame {len(frame.audio)}B")
            elif isinstance(
                frame,
                (UserStartedSpeakingFrame, UserStoppedSpeakingFrame, LLMFullResponseStartFrame,
                 LLMFullResponseEndFrame, TTSStartedFrame, TTSStoppedFrame, InterruptionFrame),
            ):
                mark(f"sink: {type(frame).__name__}")
            elif isinstance(frame, MetricsFrame):
                for d in frame.data:
                    v = getattr(d, "value", None)
                    if isinstance(v, float):
                        mark(f"sink: metric {type(d).__name__} {d.processor} = {v * 1000:.1f} ms")
        await self.push_frame(frame, direction)


async def main():
    context = LLMContext([{"role": "system", "content": "You are a test bot."}])
    user_agg, assistant_agg = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(user_turn_strategies=ExternalUserTurnStrategies()),
    )
    pipeline = Pipeline(
        [
            FakeSTT("what is the weather"),
            user_agg,
            FakeLLM(["Sunny", " and", " warm", " today", "."]),
            FakeTTS(text_aggregation_mode=TextAggregationMode.SENTENCE),
            Recorder(),
            assistant_agg,
        ]
    )
    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(enable_metrics=True),
        idle_timeout_secs=None,
        enable_rtvi=False,
    )
    started = asyncio.Event()

    @worker.event_handler("on_pipeline_started")
    async def _started(w, frame):
        started.set()

    async def drive():
        global T0
        await started.wait()
        T0 = time.perf_counter()
        mark("input: ProposedUserStartedSpeakingFrame")
        await worker.queue_frame(ProposedUserStartedSpeakingFrame())
        await asyncio.sleep(0.5)  # "user talks" for 500 ms
        mark("input: ProposedUserStoppedSpeakingFrame (speech end = t_end)")
        await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
        if BARGE_IN:
            await asyncio.sleep(0.45)  # mid-response
            mark("input: ProposedUserStartedSpeakingFrame (barge-in)")
            await worker.queue_frame(ProposedUserStartedSpeakingFrame())
        await asyncio.sleep(1.0)
        await worker.queue_frame(EndFrame())

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    await asyncio.gather(runner.run(), drive())

    for t, what in events:
        print(f"{t:8.1f} ms  {what}")
    print("\ncontext:", context.get_messages())


if __name__ == "__main__":
    asyncio.run(main())
