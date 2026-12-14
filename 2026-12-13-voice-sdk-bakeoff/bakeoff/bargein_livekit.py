"""LiveKit Agents 1.9.2 barge-in bake-off: does the agent stop, and what does history keep?

No room, no server: fake STT/LLM/TTS + a real-time fake speaker (io.AudioOutput) that plays
pushed audio on a wall clock and supports pause()/resume() like RoomIO's output (--no-pause to
turn that off). vad=None, turn_detection="stt": interruptions come from transcripts only.

Scenarios (--scenario bargein|false|both):
  bargein: 300 ms after first audio plays -> STT START_OF_SPEECH; 100 ms later
           FINAL_TRANSCRIPT "wait, actually" + END_OF_SPEECH.
  false:   300 ms after first audio -> START_OF_SPEECH; 200 ms later END_OF_SPEECH, no transcript.
  --vad:   a scripted fake VAD (speech windows set by the driver) so LiveKit can act on audio
           activity like a real VAD would. bargein: VAD speech 0.7 s from inject, transcript at
           +0.7 s; LiveKit's min_duration (0.5 s) is the signal. false: VAD speech 0.6 s, no
           transcript, so the SDK pauses and (resume_false_interruption) resumes after 2 s.
Usage: python bargein_livekit.py --runs N [--scenario both] [--no-pause] [--sync] [--vad]
  --sync: wrap the speaker in TranscriptSynchronizer so the stored text is playback-aligned.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import statistics
import sys
import time
import uuid
from importlib.metadata import version

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from common import Delays, block_network, now  # noqa: E402

from livekit import rtc  # noqa: E402
from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, APIConnectOptions, llm, stt, tts, vad  # noqa: E402
from livekit.agents.voice import Agent, AgentSession, io  # noqa: E402
from livekit.agents.voice.transcription.synchronizer import TranscriptSynchronizer  # noqa: E402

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
        self.stt_cmds: asyncio.Queue[tuple] = asyncio.Queue()
        self.llm_calls: list[str] = []
        self.first_audio = asyncio.Event()
        self.t_first_audio = 0.0
        self.events: list[tuple[str, float]] = []      # speaker calls: pause/resume/clear/segment start/end
        self.segments: list[dict] = []                 # one per playback segment
        self.vad_window: tuple[float, float] | None = None  # (start, end) of scripted user speech


class FakeVAD(vad.VAD):
    """Reports speech while now() is inside ST.vad_window, one INFERENCE_DONE per input frame."""

    def __init__(self) -> None:
        super().__init__(capabilities=vad.VADCapabilities(update_interval=0.01))

    def stream(self) -> vad.VADStream:
        return FakeVADStream(self)


class FakeVADStream(vad.VADStream):
    async def _main_task(self) -> None:
        T = vad.VADEventType
        speaking, t0, t_last = False, 0.0, now()
        async for f in self._input_ch:
            if isinstance(f, vad.VADStream._FlushSentinel):
                continue
            t = now()
            w = ST.vad_window
            inside = w is not None and w[0] <= t < w[1]
            if inside and not speaking:
                speaking, t0 = True, w[0]
                self._event_ch.send_nowait(vad.VADEvent(type=T.START_OF_SPEECH, samples_index=0, timestamp=time.time(),
                                                        speech_duration=t - t0, silence_duration=0.0, speaking=True))
            elif speaking and not inside:
                speaking, t_last = False, t
                self._event_ch.send_nowait(vad.VADEvent(type=T.END_OF_SPEECH, samples_index=0, timestamp=time.time(),
                                                        speech_duration=t - t0, silence_duration=0.0))
            self._event_ch.send_nowait(vad.VADEvent(
                type=T.INFERENCE_DONE, samples_index=0, timestamp=time.time(),
                speech_duration=(t - t0) if speaking else 0.0, silence_duration=0.0 if speaking else t - t_last,
                speaking=speaking, probability=1.0 if speaking else 0.0,
                raw_accumulated_silence=0.0 if speaking else t - t_last, raw_accumulated_speech=(t - t0) if speaking else 0.0))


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
    """Emits whatever the driver puts on ST.stt_cmds: ("start",), ("final", text), ("end",)."""

    async def _run(self) -> None:
        async def drain() -> None:
            async for _ in self._input_ch:
                pass

        drain_task = asyncio.create_task(drain())
        rid = uuid.uuid4().hex
        try:
            while True:
                getter = asyncio.create_task(ST.stt_cmds.get())
                done, _ = await asyncio.wait({drain_task, getter}, return_when=asyncio.FIRST_COMPLETED)
                if getter not in done:
                    getter.cancel()
                    return
                cmd = getter.result()
                T = stt.SpeechEventType
                if cmd[0] == "start":
                    rid = uuid.uuid4().hex
                    self._event_ch.send_nowait(stt.SpeechEvent(type=T.START_OF_SPEECH, request_id=rid,
                                                               speech_start_time=time.time()))
                elif cmd[0] == "final":
                    alt = stt.SpeechData(language="en", text=cmd[1], confidence=1.0)
                    self._event_ch.send_nowait(stt.SpeechEvent(type=T.FINAL_TRANSCRIPT, request_id=rid, alternatives=[alt]))
                elif cmd[0] == "end":
                    self._event_ch.send_nowait(stt.SpeechEvent(type=T.END_OF_SPEECH, request_id=rid,
                                                               speech_end_time=time.time()))
        finally:
            drain_task.cancel()


class FakeLLM(llm.LLM):
    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **kwargs):  # type: ignore[override]
        return FakeLLMStream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


class FakeLLMStream(llm.LLMStream):
    async def _run(self) -> None:
        msgs = [m for m in self._chat_ctx.items if m.type == "message"]
        ST.llm_calls.append(f"{msgs[-1].role}: {msgs[-1].text_content}" if msgs else "")
        tokens = REPLY_1 if len(ST.llm_calls) == 1 else REPLY_2
        rid = uuid.uuid4().hex
        await asyncio.sleep(ST.d.llm_ttft)
        for i, tok in enumerate(tokens):
            if i:
                await asyncio.sleep(ST.d.token_gap)
            self._event_ch.send_nowait(llm.ChatChunk(id=rid, delta=llm.ChoiceDelta(role="assistant", content=tok)))


class FakeTTS(tts.TTS):
    """Non-streaming: LiveKit wraps it in a sentence StreamAdapter (same unit as Pipecat's default)."""

    def __init__(self) -> None:
        super().__init__(capabilities=tts.TTSCapabilities(streaming=False), sample_rate=SR, num_channels=1)

    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):  # type: ignore[override]
        return FakeChunked(tts=self, input_text=text, conn_options=conn_options)


class FakeChunked(tts.ChunkedStream):
    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        output_emitter.initialize(request_id=uuid.uuid4().hex, sample_rate=SR, num_channels=1,
                                  mime_type="audio/pcm", frame_size_ms=10)
        await asyncio.sleep(ST.d.tts_ttfb)
        n = max(1, len(self.input_text.split()))
        output_emitter.push(speechlike(n))
        output_emitter.flush()


class SpeakerOutput(io.AudioOutput):
    """Real-time fake speaker. Frames arrive faster than real time; a wall clock plays them.

    pause() freezes the clock, resume() restarts it, clear_buffer() stops playback for good and
    reports playback_position (seconds heard) in on_playback_finished.
    """

    def __init__(self, can_pause: bool) -> None:
        super().__init__(label="speaker", capabilities=io.AudioOutputCapabilities(pause=can_pause), sample_rate=SR)
        self._reset()
        self._task: asyncio.Task | None = None

    def _reset(self) -> None:
        self._pushed = 0.0
        self._acc = 0.0          # played before the current run
        self._run_start = 0.0    # wall time the current run started
        self._paused = False
        self._cleared = False
        self._seg: dict | None = None

    def position(self) -> float:
        run = 0.0 if self._paused or not self._seg else now() - self._run_start
        return min(self._pushed, self._acc + run)

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        await super().capture_frame(frame)
        if self._seg is None:
            self._run_start = now()
            self._seg = {"start": self._run_start, "events": []}
            ST.segments.append(self._seg)
            if not ST.first_audio.is_set():
                ST.t_first_audio = self._run_start
                ST.first_audio.set()
            self.on_playback_started(created_at=time.time())
        self._pushed += frame.duration

    def flush(self) -> None:
        super().flush()
        if self._seg is not None and self._task is None:
            self._task = asyncio.create_task(self._playout())

    def clear_buffer(self) -> None:
        if self._seg is not None and not self._cleared:
            self._acc, self._paused, self._cleared = self.position(), True, True
            self._seg["events"].append(("clear_buffer", now(), round(self._acc, 3)))
            if self._task is None:
                self._task = asyncio.create_task(self._playout())

    def pause(self) -> None:
        if self._seg is not None and not self._paused:
            self._acc, self._paused = self.position(), True
            self._seg["events"].append(("pause", now(), round(self._acc, 3)))

    def resume(self) -> None:
        if self._seg is not None and self._paused and not self._cleared:
            self._paused, self._run_start = False, now()
            self._seg["events"].append(("resume", now(), round(self._acc, 3)))

    async def _playout(self) -> None:
        while not self._cleared and not (not self._paused and self.position() >= self._pushed):
            await asyncio.sleep(0.005)
        pos, seg, interrupted = self.position(), self._seg, self._cleared
        assert seg is not None
        seg.update(end=now(), played_s=round(pos, 3), pushed_s=round(self._pushed, 3), interrupted=interrupted)
        self._reset()
        self._task = None
        self.on_playback_finished(playback_position=pos, interrupted=interrupted)


class NullText(io.TextOutput):
    """End of the text chain for TranscriptSynchronizer (--sync)."""

    def __init__(self) -> None:
        super().__init__(label="null", next_in_chain=None)

    async def capture_text(self, text: str) -> None:
        pass

    def flush(self) -> None:
        pass


def msgs(session) -> list:
    return [m for m in session.history.items if m.type == "message"]


async def one_run(d: Delays, scenario: str, can_pause: bool, sync: bool, use_vad: bool = False) -> dict:
    global ST
    ST = State(d)
    session = AgentSession(
        stt=FakeSTT(), llm=FakeLLM(), tts=FakeTTS(), vad=FakeVAD() if use_vad else None,
        turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.0, "max_delay": 1.0},
                       "preemptive_generation": {"enabled": False}},  # interruption: SDK defaults
        user_away_timeout=None, aec_warmup_duration=None)
    false_ints: list[float] = []
    session.on("agent_false_interruption", lambda ev: false_ints.append(now()))
    audio_in, speaker = SilentAudioInput(), SpeakerOutput(can_pause)
    session.input.audio = audio_in
    if sync:
        synchro = TranscriptSynchronizer(next_in_chain_audio=speaker, next_in_chain_text=NullText())
        session.output.audio, session.output.transcription = synchro.audio_output, synchro.text_output
    else:
        session.output.audio = speaker
    await session.start(Agent(instructions="test"), record=False)
    await asyncio.sleep(0.3)

    # user turn 1
    ST.stt_cmds.put_nowait(("start",))
    await asyncio.sleep(0.2 + d.stt)
    ST.stt_cmds.put_nowait(("final", USER_1))
    ST.stt_cmds.put_nowait(("end",))
    await asyncio.wait_for(ST.first_audio.wait(), timeout=10)
    await asyncio.sleep(max(0.0, ST.t_first_audio + INJECT_AFTER - now()))
    t_inject = now()
    t_signal = None
    ST.stt_cmds.put_nowait(("start",))
    if use_vad:
        speech = 0.7 if scenario == "bargein" else 0.6
        ST.vad_window = (t_inject, t_inject + speech)
        # signal = the moment VAD speech reaches LiveKit's interruption min_duration
        t_signal = t_inject + session.options.interruption["min_duration"]
        await asyncio.sleep(speech)
        if scenario == "bargein":
            ST.stt_cmds.put_nowait(("final", BARGE_TRANSCRIPT))
        ST.stt_cmds.put_nowait(("end",))
    elif scenario == "bargein":
        await asyncio.sleep(0.100)
        t_signal = now()  # the final transcript is what LiveKit (vad=None) acts on
        ST.stt_cmds.put_nowait(("final", BARGE_TRANSCRIPT))
        ST.stt_cmds.put_nowait(("end",))
    else:
        await asyncio.sleep(0.200)
        ST.stt_cmds.put_nowait(("end",))
        t_signal = None
    # settle: every segment finished, and either a second reply played or 3 s of quiet passed
    end = now() + 10
    while now() < end:
        await asyncio.sleep(0.02)
        idle = all("end" in s for s in ST.segments)
        if idle and (len(ST.segments) >= 2 or now() - ST.segments[0].get("end", now()) > 3.0):
            break
    await asyncio.sleep(0.3)
    hist = [{"role": m.role, "content": m.text_content, "interrupted": m.interrupted} for m in msgs(session)]
    audio_in.close()
    await session.aclose()

    seg1 = ST.segments[0]
    ev = seg1["events"]
    stop_ev = next((e for e in ev if e[0] in ("pause", "clear_buffer") and e[1] >= t_inject - 0.01), None)
    resumed = any(e[0] == "resume" for e in ev)
    cleared = any(e[0] == "clear_buffer" for e in ev)
    outcome = ("stopped" if cleared and not resumed else "paused_then_resumed" if resumed
               else "paused" if stop_ev else "kept_talking")
    # reply 1 = assistant message(s) between the first and second user messages (none if dropped)
    u_idx = [i for i, h in enumerate(hist) if h["role"] == "user"] + [len(hist)]
    a_msgs = [h for h in hist[u_idx[0]:u_idx[1]] if h["role"] == "assistant"]
    reply1 = a_msgs[0] if a_msgs else {"content": "", "interrupted": None}
    played = seg1["played_s"]
    words_played = int(played / AUDIO_PER_WORD + 1e-6)
    words_stored = len((reply1["content"] or "").split())
    return {
        "t_inject_ms": round((t_inject - ST.t_first_audio) * 1000, 1),
        "t_audio_stopped_ms": round((stop_ev[1] - t_inject) * 1000, 1) if stop_ev else None,
        "stop_call": stop_ev[0] if stop_ev else None,
        # Stop = last sample played: this speaker's clock freezes on pause/clear, so the call time
        # is the last sample. Signal = the scripted final transcript (100 ms after speech start).
        "t_signal_ms": round((t_signal - t_inject) * 1000, 1) if t_signal else None,
        "t_from_signal_ms": round((stop_ev[1] - t_signal) * 1000, 1) if stop_ev and t_signal else None,
        "played_s": played,
        "full_reply_s": round(len("".join(REPLY_1).split()) * AUDIO_PER_WORD, 3),
        "outcome": outcome,
        "speaker_events_ms": [(e[0], round((e[1] - t_inject) * 1000, 1), e[2]) for e in ev],
        "false_interruption_events_ms": [round((t - t_inject) * 1000, 1) for t in false_ints],
        "t_second_audio_ms": round((ST.segments[1]["start"] - t_inject) * 1000, 1) if len(ST.segments) > 1 else None,
        "reply1_stored_text": reply1["content"],
        "reply1_interrupted_flag": reply1["interrupted"],
        "words_played": words_played,
        "words_stored": words_stored,
        "stored_matches_played": words_stored == words_played,
        "llm_calls": ST.llm_calls,
        "history": hist,
    }


def med(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 3) if xs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--scenario", default="both", choices=["bargein", "false", "both"])
    ap.add_argument("--no-pause", action="store_true", help="speaker without pause capability")
    ap.add_argument("--sync", action="store_true", help="use TranscriptSynchronizer")
    ap.add_argument("--vad", action="store_true", help="scripted fake VAD drives interruptions")
    ap.add_argument("--inject-ms", type=float, default=300.0, help="user speech starts this long after first audio")
    ap.add_argument("--out", default="results/bargein_livekit.json")
    a = ap.parse_args()
    global INJECT_AFTER
    INJECT_AFTER = a.inject_ms / 1000.0
    logging.basicConfig(level=logging.ERROR)
    block_network()
    d = Delays()
    scen = ["bargein", "false"] if a.scenario == "both" else [a.scenario]
    out: dict = {"sdk": "livekit-agents", "version": version("livekit-agents"), "audio_per_word_s": AUDIO_PER_WORD,
                 "inject_after_first_audio_ms": INJECT_AFTER * 1000, "speaker_can_pause": not a.no_pause,
                 "transcript_synchronizer": a.sync, "fake_vad": a.vad, "scenarios": {}}
    line = []
    for s in scen:
        runs = [asyncio.run(one_run(d, s, not a.no_pause, a.sync, a.vad)) for _ in range(a.runs)]
        summ = {
            "t_inject_ms_median": med([r["t_inject_ms"] for r in runs]),
            "t_audio_stopped_ms_median": med([r["t_audio_stopped_ms"] for r in runs]),
            "t_audio_stopped_ms_max": max((r["t_audio_stopped_ms"] or 0) for r in runs),
            "t_signal_ms_median": med([r["t_signal_ms"] for r in runs]),
            "t_from_signal_ms_median": med([r["t_from_signal_ms"] for r in runs]),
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
    tag = ("" if not a.no_pause else " no-pause") + (" sync" if a.sync else "") + (" vad" if a.vad else "")
    print(f"livekit {out['version']}{tag} n={a.runs} | " + " | ".join(line))


if __name__ == "__main__":
    main()
