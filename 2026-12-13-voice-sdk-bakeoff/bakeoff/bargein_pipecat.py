"""Pipecat 1.18 barge-in bake-off: does the bot stop, and what does history keep?

Pipeline: user aggregator -> fake LLM -> fake TTS -> SpeakerTransport -> assistant aggregator.
SpeakerTransport is a real BaseOutputTransport (MediaSender chunking, interruption handling,
BotStarted/StoppedSpeakingFrame) whose write_audio_frame sleeps each chunk's duration: a
real-time fake speaker, no network.

Scenarios (--scenario bargein|false|both):
  bargein: 300 ms after first audio plays -> ProposedUserStartedSpeakingFrame; 100 ms later
           TranscriptionFrame "wait, actually" + ProposedUserStoppedSpeakingFrame.
  false:   300 ms after first audio -> ProposedUserStartedSpeakingFrame; 200 ms later
           ProposedUserStoppedSpeakingFrame, no transcript.
  --vad-start-ms X (bargein only): the start-of-turn frame arrives X ms after speech start, as a
           real VAD would send it after confirming speech (VADParams.start_secs, 0.2 s by default);
           the transcript then follows 100 ms after speech start or right after the start frame.
Usage: python bargein_pipecat.py --runs N [--scenario both] [--vad-start-ms 200] [--out results/bargein_pipecat.json]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
from importlib.metadata import version

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from common import Delays, block_network, now  # noqa: E402

from loguru import logger  # noqa: E402

logger.remove()
logger.add(sys.stderr, level="ERROR")

from pipecat.frames.frames import (  # noqa: E402
    BotStartedSpeakingFrame, BotStoppedSpeakingFrame, EndFrame, Frame, InterruptionFrame,
    LLMContextFrame, LLMFullResponseEndFrame, LLMFullResponseStartFrame, OutputAudioRawFrame,
    ProposedUserStartedSpeakingFrame, ProposedUserStoppedSpeakingFrame, StartFrame,
    TranscriptionFrame, TTSAudioRawFrame,
)
from pipecat.pipeline.pipeline import Pipeline  # noqa: E402
from pipecat.pipeline.worker import PipelineParams, PipelineWorker  # noqa: E402
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402
from pipecat.processors.aggregators.llm_response_universal import (  # noqa: E402
    LLMContextAggregatorPair, LLMUserAggregatorParams,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor  # noqa: E402
from pipecat.services.llm_service import LLMService  # noqa: E402
from pipecat.services.settings import LLMSettings, TTSSettings  # noqa: E402
from pipecat.services.tts_service import TTSService  # noqa: E402
from pipecat.transports.base_output import BaseOutputTransport  # noqa: E402
from pipecat.transports.base_transport import TransportParams  # noqa: E402
from pipecat.turns.user_turn_strategies import ExternalUserTurnStrategies  # noqa: E402
from pipecat.utils.time import time_now_iso8601  # noqa: E402
from pipecat.workers.runner import WorkerRunner  # noqa: E402

SR = 24000
AUDIO_PER_WORD = 0.15
USER_1 = "tell me about the weekend weather"
REPLY_1 = ["Saturday", " looks", " sunny", " with", " highs", " near", " 75", ".",
           " Sunday", " brings", " clouds", " and", " a", " chance", " of", " rain", ".",
           " Pack", " an", " umbrella", " just", " in", " case", "."]  # 24 tokens, 21 words, 3.15 s
REPLY_2 = ["Sure", ",", " go", " ahead", "."]
INJECT_AFTER = 0.300
BARGE_TRANSCRIPT = "wait, actually"


def speechlike(words: int) -> bytes:
    """One noise 'syllable' per word (Hann envelope), so audio is non-silent and rate-detectable."""
    n = int(SR * AUDIO_PER_WORD)
    env = np.hanning(n) * 8000
    rng = np.random.default_rng(0)
    return b"".join((env * rng.standard_normal(n)).astype(np.int16).tobytes() for _ in range(words))


class State:
    def __init__(self, d: Delays):
        self.d = d
        self.llm_calls: list[str] = []      # last context message role:content per LLM call
        self.writes: list[tuple[float, float]] = []  # (start, duration) of each chunk played
        self.first_audio = asyncio.Event()
        self.t_first_audio = 0.0
        self.events: list[tuple[str, float]] = []   # BotStarted/Stopped, interruption, at speaker
        self.turns_stopped: list[dict] = []          # on_assistant_turn_stopped messages
        self.turn_stopped = asyncio.Event()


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
            last = frame.context.get_messages()[-1]
            self.st.llm_calls.append(f"{last.get('role')}: {last.get('content')}")
            tokens = REPLY_1 if len(self.st.llm_calls) == 1 else REPLY_2
            await self.push_frame(LLMFullResponseStartFrame())
            try:
                await asyncio.sleep(self.st.d.llm_ttft)
                for i, tok in enumerate(tokens):
                    if i:
                        await asyncio.sleep(self.st.d.token_gap)
                    await self._push_llm_text(tok)
            finally:
                await self.push_frame(LLMFullResponseEndFrame())
        else:
            await self.push_frame(frame, direction)


class FakeTTS(TTSService):
    """One audio frame per sentence (default SENTENCE aggregation), 0.15 s per word."""

    def __init__(self, st: State, **kw):
        super().__init__(sample_rate=SR, push_start_frame=True, push_stop_frames=True,
                         settings=TTSSettings(model=None, voice=None, language=None), **kw)
        self.st = st

    async def run_tts(self, text: str, context_id: str):
        await asyncio.sleep(self.st.d.tts_ttfb)
        n = max(1, len(text.split()))
        yield TTSAudioRawFrame(speechlike(n), SR, 1, context_id=context_id)


class SpeakerTransport(BaseOutputTransport):
    """Real output transport; write_audio_frame paces chunks in real time like a sound card."""

    def __init__(self, st: State):
        super().__init__(TransportParams(audio_out_enabled=True, audio_out_sample_rate=SR,
                                         audio_out_end_silence_secs=0))
        self.st = st
        self._play_clock = 0.0

    async def start(self, frame: StartFrame):
        await super().start(frame)
        await self.set_transport_ready(frame)

    async def write_audio_frame(self, frame: OutputAudioRawFrame) -> bool:
        dur = len(frame.audio) / (frame.sample_rate * 2 * frame.num_channels)
        t = now()
        start = max(t, self._play_clock)  # underrun -> clock restarts now
        if not self.st.first_audio.is_set():
            self.st.t_first_audio = start
            self.st.first_audio.set()
        self._play_clock = start + dur
        await asyncio.sleep(self._play_clock - now())
        self.st.writes.append((start, dur))
        return True

    async def push_frame(self, frame: Frame, direction: FrameDirection = FrameDirection.DOWNSTREAM):
        if direction == FrameDirection.DOWNSTREAM and isinstance(frame, (BotStartedSpeakingFrame, BotStoppedSpeakingFrame)):
            self.st.events.append((type(frame).__name__, now()))
        await super().push_frame(frame, direction)

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        if isinstance(frame, InterruptionFrame):
            self.st.events.append(("InterruptionFrame@speaker", now()))
        await super().process_frame(frame, direction)


def segments(writes: list[tuple[float, float]], gap: float = 0.1) -> list[list[tuple[float, float]]]:
    """Group played chunks into contiguous utterances (a gap > 100 ms starts a new one)."""
    segs: list[list[tuple[float, float]]] = []
    for w in writes:
        if segs and w[0] - (segs[-1][-1][0] + segs[-1][-1][1]) <= gap:
            segs[-1].append(w)
        else:
            segs.append([w])
    return segs


async def one_run(d: Delays, scenario: str, vad_start: float = 0.0) -> dict:
    st = State(d)
    context = LLMContext([{"role": "system", "content": "test"}])
    user_agg, assistant_agg = LLMContextAggregatorPair(
        context, user_params=LLMUserAggregatorParams(user_turn_strategies=ExternalUserTurnStrategies()))
    pipeline = Pipeline([user_agg, FakeLLM(st), FakeTTS(st), SpeakerTransport(st), assistant_agg])
    worker = PipelineWorker(pipeline, params=PipelineParams(enable_metrics=False),
                            idle_timeout_secs=None, enable_rtvi=False)
    started = asyncio.Event()
    res: dict = {}

    @worker.event_handler("on_pipeline_started")
    async def _started(w, frame):
        started.set()

    @assistant_agg.event_handler("on_assistant_turn_stopped")
    async def _turn_stopped(agg, message):
        st.turns_stopped.append({"content": message.content, "interrupted": message.interrupted, "t": now()})
        st.turn_stopped.set()

    async def wait_turns(n: int, timeout: float) -> None:
        end = now() + timeout
        while len(st.turns_stopped) < n and now() < end:
            st.turn_stopped.clear()
            try:
                await asyncio.wait_for(st.turn_stopped.wait(), timeout=max(0.01, end - now()))
            except asyncio.TimeoutError:
                break

    async def drive():
        await started.wait()
        # user turn 1
        await worker.queue_frame(ProposedUserStartedSpeakingFrame())
        await asyncio.sleep(0.2)
        await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
        await asyncio.sleep(d.stt)
        await worker.queue_frame(TranscriptionFrame(USER_1, user_id="u", timestamp=time_now_iso8601(), finalized=True))
        await asyncio.wait_for(st.first_audio.wait(), timeout=10)
        await asyncio.sleep(max(0.0, st.t_first_audio + INJECT_AFTER - now()))
        t_inject = now()
        if vad_start:
            await asyncio.sleep(vad_start)
        await worker.queue_frame(ProposedUserStartedSpeakingFrame())
        if scenario == "bargein":
            await asyncio.sleep(max(0.0, 0.100 - vad_start) if not vad_start else 0.001)
            await worker.queue_frame(TranscriptionFrame(BARGE_TRANSCRIPT, user_id="u",
                                                        timestamp=time_now_iso8601(), finalized=True))
            await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
        else:
            await asyncio.sleep(0.200)
            await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
        # settle: reply 1 closed + any second reply (bargein answer or empty-turn recovery) closed
        await wait_turns(2, timeout=8)
        await asyncio.sleep(0.5)
        res["t_inject"] = t_inject
        await worker.queue_frame(EndFrame())

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    await asyncio.gather(runner.run(), drive())

    t0, ti = st.t_first_audio, res["t_inject"]
    segs = segments(st.writes)
    first = segs[0]
    end_first = first[-1][0] + first[-1][1]
    played = sum(dur for _, dur in first)
    full = len("".join(REPLY_1).split()) * AUDIO_PER_WORD
    stopped = played < full - 0.05
    hist = [{"role": m["role"], "content": m["content"]} for m in context.get_messages() if m["role"] != "system"]
    reply1 = st.turns_stopped[0] if st.turns_stopped else {"content": "", "interrupted": None}
    words_played = int(played / AUDIO_PER_WORD + 1e-6)
    words_stored = len(reply1["content"].split())
    return {
        "t_inject_ms": round((ti - t0) * 1000, 1),
        "t_audio_stopped_ms": round((end_first - ti) * 1000, 1) if stopped else None,
        # Stop = last sample played (end of the last chunk the speaker played). Signal = the
        # start-of-turn frame Pipecat acts on, sent at speech start, so signal delay is 0.
        "t_signal_ms": round(vad_start * 1000, 1),
        "t_from_signal_ms": round((end_first - ti - vad_start) * 1000, 1) if stopped else None,
        "t_decision_ms": next((round((t - ti) * 1000, 1) for n, t in st.events
                               if n == "InterruptionFrame@speaker" and t >= ti - 0.01), None),
        "played_s": round(played, 3),
        "full_reply_s": round(full, 3),
        "outcome": "stopped" if stopped else "kept_talking",
        "resumed_same_reply": False,  # Pipecat has no pause/resume of an interrupted reply
        "t_second_audio_ms": round((segs[1][0][0] - ti) * 1000, 1) if len(segs) > 1 else None,
        "speaker_events_ms": [(n, round((t - ti) * 1000, 1)) for n, t in st.events if t >= ti - 0.01],
        "reply1_stored_text": reply1["content"],
        "reply1_interrupted_flag": reply1["interrupted"],
        "words_played": words_played,
        "words_stored": words_stored,
        "stored_matches_played": words_stored == words_played,
        "llm_calls": st.llm_calls,
        "history": hist,
    }


def med(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 3) if xs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--scenario", default="both", choices=["bargein", "false", "both"])
    ap.add_argument("--inject-ms", type=float, default=300.0, help="user speech starts this long after first audio")
    ap.add_argument("--vad-start-ms", type=float, default=0.0, help="start frame this long after speech start (bargein only)")
    ap.add_argument("--out", default="results/bargein_pipecat.json")
    a = ap.parse_args()
    global INJECT_AFTER
    INJECT_AFTER = a.inject_ms / 1000.0
    block_network()
    d = Delays()
    scen = ["bargein", "false"] if a.scenario == "both" else [a.scenario]
    if a.vad_start_ms:
        scen = ["bargein"]
    out: dict = {"sdk": "pipecat", "version": version("pipecat-ai"), "audio_per_word_s": AUDIO_PER_WORD,
                 "inject_after_first_audio_ms": INJECT_AFTER * 1000, "vad_start_ms": a.vad_start_ms, "scenarios": {}}
    line = []
    for s in scen:
        runs = [asyncio.run(one_run(d, s, a.vad_start_ms / 1000.0)) for _ in range(a.runs)]
        summ = {
            "t_inject_ms_median": med([r["t_inject_ms"] for r in runs]),
            "t_audio_stopped_ms_median": med([r["t_audio_stopped_ms"] for r in runs]),
            "t_audio_stopped_ms_max": max((r["t_audio_stopped_ms"] or 0) for r in runs),
            "t_signal_ms_median": med([r["t_signal_ms"] for r in runs]),
            "t_from_signal_ms_median": med([r["t_from_signal_ms"] for r in runs]),
            "t_decision_ms_median": med([r["t_decision_ms"] for r in runs]),
            "played_s_median": med([r["played_s"] for r in runs]),
            "t_second_audio_ms_median": med([r["t_second_audio_ms"] for r in runs]),
            "outcomes": sorted({r["outcome"] for r in runs}),
            "stored_matches_played": sum(r["stored_matches_played"] for r in runs),
            "interrupted_flags": sorted({str(r["reply1_interrupted_flag"]) for r in runs}),
        }
        out["scenarios"][s] = {"summary": summ, "runs": runs}
        r0 = runs[0]
        line.append(f"{s}: stop {summ['t_audio_stopped_ms_median']} ms after inject (max {summ['t_audio_stopped_ms_max']}),"
                    f" played {summ['played_s_median']} s, outcome {summ['outcomes']}, words played/stored"
                    f" {r0['words_played']}/{r0['words_stored']} match {summ['stored_matches_played']}/{len(runs)},"
                    f" interrupted={summ['interrupted_flags']}, next reply audio +{summ['t_second_audio_ms_median']} ms,"
                    f" llm calls {len(r0['llm_calls'])}")
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1)
    print(f"pipecat {out['version']} n={a.runs} | " + " | ".join(line))


if __name__ == "__main__":
    main()
