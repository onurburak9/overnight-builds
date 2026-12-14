"""Pipecat 1.18 bake-off harness: SCRIPT through fake STT -> user aggregator -> fake LLM -> fake TTS.

Usage: python harness_pipecat.py --profile defaults|token --runs N [--scale K] [--out results/x.json]
  defaults: TTS text aggregation SENTENCE (Pipecat's default)
  token:    TTS aggregation TOKEN (each token synthesized on its own), default 40 ms output chunks
  token_10ms: TOKEN with audio_out_10ms_chunks=1 (the fake's 30 ms first-word audio no longer waits)
First audio = first audio chunk reaching the output transport's write_audio_frame (a real
BaseOutputTransport subclass), the same point as LiveKit's AudioOutput.capture_frame. (Before the
Dec 14 fix it was a recorder right after TTS; review H2.)
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from importlib.metadata import version

sys.path.insert(0, __import__("os").path.dirname(__file__))
from common import SCRIPT, Delays, Turn, block_network, ideal_first_audio_ms, ms, now, write_results  # noqa: E402

from loguru import logger  # noqa: E402

logger.remove()
logger.add(sys.stderr, level="ERROR")

from pipecat.frames.frames import (  # noqa: E402
    EndFrame, Frame, LLMContextFrame, LLMFullResponseEndFrame, LLMFullResponseStartFrame,
    ProposedUserStartedSpeakingFrame, ProposedUserStoppedSpeakingFrame, TranscriptionFrame,
    TTSAudioRawFrame, TTSTextFrame,
)
from pipecat.pipeline.pipeline import Pipeline  # noqa: E402
from pipecat.pipeline.worker import PipelineParams, PipelineWorker  # noqa: E402
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402
from pipecat.processors.aggregators.llm_response_universal import (  # noqa: E402
    LLMContextAggregatorPair, LLMUserAggregatorParams,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor  # noqa: E402
from pipecat.services.llm_service import LLMService  # noqa: E402
from pipecat.services.settings import LLMSettings, STTSettings, TTSSettings  # noqa: E402
from pipecat.services.stt_service import STTService  # noqa: E402
from pipecat.services.tts_service import TextAggregationMode, TTSService  # noqa: E402
from pipecat.frames.frames import OutputAudioRawFrame, StartFrame  # noqa: E402
from pipecat.transports.base_output import BaseOutputTransport  # noqa: E402
from pipecat.transports.base_transport import TransportParams  # noqa: E402
from pipecat.turns.user_turn_strategies import ExternalUserTurnStrategies  # noqa: E402
from pipecat.utils.time import time_now_iso8601  # noqa: E402
from pipecat.workers.runner import WorkerRunner  # noqa: E402


class State:
    def __init__(self, d: Delays):
        self.d = d
        self.turn_i = 0
        self.t0 = 0.0
        self.turns: list[Turn] = []
        self.reply_done = asyncio.Event()

    @property
    def cur(self) -> Turn:
        return self.turns[-1]


class FakeSTT(STTService):
    def __init__(self, st: State, **kw):
        super().__init__(ttfs_p99_latency=st.d.stt, settings=STTSettings(model=None, language=None), **kw)
        self.st = st

    async def run_stt(self, audio: bytes):
        yield None

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, ProposedUserStoppedSpeakingFrame):
            self.create_task(self._emit(), "fake_stt_emit")

    async def _emit(self):
        await asyncio.sleep(self.st.d.stt)
        self.st.cur.transcript_ms = ms(now(), self.st.t0)
        await self.push_frame(TranscriptionFrame(SCRIPT[self.st.turn_i][0], user_id="u",
                                                 timestamp=time_now_iso8601(), finalized=True))


class FakeLLM(LLMService):
    def __init__(self, st: State, **kw):
        settings = LLMSettings(model=None, temperature=None, max_tokens=None, top_p=None, top_k=None,
                               frequency_penalty=None, presence_penalty=None, seed=None,
                               filter_incomplete_user_turns=None, user_turn_completion_config=None)
        super().__init__(settings=settings, **kw)
        self.st = st

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMContextFrame):
            tokens = SCRIPT[self.st.turn_i][1]
            await self.push_frame(LLMFullResponseStartFrame())
            try:
                await asyncio.sleep(self.st.d.llm_ttft)
                for i, tok in enumerate(tokens):
                    if i:
                        await asyncio.sleep(self.st.d.token_gap)
                    else:
                        self.st.cur.llm_first_token_ms = ms(now(), self.st.t0)
                    await self._push_llm_text(tok)
            finally:
                await self.push_frame(LLMFullResponseEndFrame())
        else:
            await self.push_frame(frame, direction)


class FakeTTS(TTSService):
    def __init__(self, st: State, **kw):
        super().__init__(sample_rate=24000, push_start_frame=True, push_stop_frames=True,
                         settings=TTSSettings(model=None, voice=None, language=None), **kw)
        self.st = st

    async def run_tts(self, text: str, context_id: str):
        if self.st.cur.tts_first_text_ms is None:
            self.st.cur.tts_first_text_ms = ms(now(), self.st.t0)
            self.st.cur.extra["tts_first_text"] = text
        await asyncio.sleep(self.st.d.tts_ttfb)
        n = max(1, len(text.split()))
        yield TTSAudioRawFrame(b"\x00\x00" * int(24000 * self.st.d.audio_per_token * n), 24000, 1,
                               context_id=context_id)


class SinkTransport(BaseOutputTransport):
    """Real output transport as the speaker. First audio is stamped when the first chunk of a turn
    reaches write_audio_frame. No playout pacing, like the LiveKit harness's capture_frame stamp."""

    def __init__(self, st: State, chunks_10ms: int = 4):
        # audio_out_10ms_chunks=4 is Pipecat's default: audio is held until 40 ms are buffered.
        super().__init__(TransportParams(audio_out_enabled=True, audio_out_sample_rate=24000,
                                         audio_out_end_silence_secs=0, audio_out_10ms_chunks=chunks_10ms))
        self.st = st

    async def start(self, frame: StartFrame):
        await super().start(frame)
        await self.set_transport_ready(frame)

    async def write_audio_frame(self, frame: OutputAudioRawFrame) -> bool:
        if self.st.turns and self.st.cur.first_audio_ms is None:
            self.st.cur.first_audio_ms = ms(now(), self.st.t0)
        return True


class Recorder(FrameProcessor):
    def __init__(self, st: State):
        super().__init__()
        self.st = st

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if direction == FrameDirection.DOWNSTREAM:
            if isinstance(frame, TTSAudioRawFrame) and self.st.cur.extra.get("tts_audio_out_ms") is None:
                self.st.cur.extra["tts_audio_out_ms"] = ms(now(), self.st.t0)
            elif isinstance(frame, LLMFullResponseEndFrame):
                self.st.reply_done.set()
        await self.push_frame(frame, direction)


async def one_run(d: Delays, mode: TextAggregationMode, speech_s: float = 0.2, chunks_10ms: int = 4) -> tuple[list[Turn], list]:
    st = State(d)
    context = LLMContext([{"role": "system", "content": "test"}])
    user_agg, assistant_agg = LLMContextAggregatorPair(
        context, user_params=LLMUserAggregatorParams(user_turn_strategies=ExternalUserTurnStrategies()))
    pipeline = Pipeline([FakeSTT(st), user_agg, FakeLLM(st), FakeTTS(st, text_aggregation_mode=mode),
                         Recorder(st), SinkTransport(st, chunks_10ms), assistant_agg])
    worker = PipelineWorker(pipeline, params=PipelineParams(enable_metrics=False),
                            idle_timeout_secs=None, enable_rtvi=False)
    started = asyncio.Event()

    @worker.event_handler("on_pipeline_started")
    async def _started(w, frame):
        started.set()

    async def drive():
        await started.wait()
        for i in range(len(SCRIPT)):
            st.turn_i = i
            st.turns.append(Turn(index=i))
            st.reply_done.clear()
            await worker.queue_frame(ProposedUserStartedSpeakingFrame())
            await asyncio.sleep(speech_s)
            st.t0 = now()
            await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
            await asyncio.wait_for(st.reply_done.wait(), timeout=10)
            await asyncio.sleep(0.05)  # let audio frames and history settle
        await worker.queue_frame(EndFrame())

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    await asyncio.gather(runner.run(), drive())
    return st.turns, context.get_messages()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="defaults", choices=["defaults", "token", "token_10ms"])
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--chunks", type=int, help="override audio_out_10ms_chunks (default: 4, or 1 for token_10ms)")
    ap.add_argument("--out")
    a = ap.parse_args()
    block_network()
    d = Delays().scaled(a.scale)
    mode = TextAggregationMode.TOKEN if a.profile.startswith("token") else TextAggregationMode.SENTENCE
    chunks = a.chunks or (1 if a.profile == "token_10ms" else 4)
    runs, history = [], None
    for _ in range(a.runs):
        turns, history = asyncio.run(one_run(d, mode, chunks_10ms=chunks))
        runs.append(turns)
    wait = mode == TextAggregationMode.SENTENCE
    ideal = lambda i: ideal_first_audio_ms(d, SCRIPT[i][1], wait_for_sentence=wait)  # noqa: E731
    out = a.out or f"results/pipecat_{a.profile}.json"
    r = write_results(out, "pipecat", version("pipecat-ai"), a.profile, d, runs, ideal, lookahead_tokens=1 if wait else 0,
                      notes=f"TTS aggregation {mode.name}, output chunk {chunks * 10} ms")
    r_hist = [m for m in history if m["role"] != "system"]
    print(f"pipecat {a.profile}: first audio median {r['first_audio_ms']['median']} p90 {r['first_audio_ms']['p90']}"
          f" ideal median {r['ideal_first_audio_ms']['median']} overhead median {r['overhead_ms']['median']}"
          f" p90 {r['overhead_ms']['p90']} | mode wait {r['mode_wait_ms']['median']} framework {r['framework_ms']['median']}"
          f" p90 {r['framework_ms']['p90']}; history msgs {len(r_hist)}")


if __name__ == "__main__":
    main()
