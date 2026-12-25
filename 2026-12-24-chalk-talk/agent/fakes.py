"""A scripted ear and a model that records what it was asked. No keys, no audio models."""
import asyncio
import time

from livekit import rtc
from livekit.agents import llm, stt
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from livekit.agents.voice import io


class Silence(io.AudioInput):
    def __init__(self) -> None:
        super().__init__(label="silence")

    async def __anext__(self) -> rtc.AudioFrame:
        await asyncio.sleep(0.05)
        return rtc.AudioFrame(bytes(1600), 16000, 1, 800)


class ScriptedSTT(stt.STT):
    """script: [(seconds, event, text)] with event in start / interim / preflight / final / end."""

    def __init__(self, script) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=True))
        self.script = script

    async def _recognize_impl(self, *a, **k):
        raise NotImplementedError

    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k):
        return _Stream(self, conn_options)


class _Stream(stt.RecognizeStream):
    def __init__(self, s, conn) -> None:
        super().__init__(stt=s, conn_options=conn)

    async def _run(self) -> None:
        E = stt.SpeechEventType
        kind = {"start": E.START_OF_SPEECH, "interim": E.INTERIM_TRANSCRIPT, "preflight": E.PREFLIGHT_TRANSCRIPT, "final": E.FINAL_TRANSCRIPT, "end": E.END_OF_SPEECH}
        t0 = time.time()
        for at, ev, text in self._stt.script:
            await asyncio.sleep(max(0, t0 + at - time.time()))
            alt = [stt.SpeechData(language="en", text=text, confidence=1.0)] if text else []
            self._event_ch.send_nowait(stt.SpeechEvent(type=kind[ev], alternatives=alt))
        async for _ in self._input_ch:
            pass


class RecordingLLM(llm.LLM):
    def __init__(self, delay: float = 0.3) -> None:
        super().__init__()
        self.asked: list[tuple[float, str]] = []
        self.delay = delay

    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k):
        user = [i for i in chat_ctx.items if i.type == "message" and i.role == "user"]
        self.asked.append((time.time(), "\n".join(user[-1].content) if user else ""))
        self.last_ctx = chat_ctx
        return _Reply(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options, n=len(self.asked))


class _Reply(llm.LLMStream):
    def __init__(self, m, *, n, **k) -> None:
        super().__init__(m, **k)
        self.n = n

    async def _run(self) -> None:
        await asyncio.sleep(self._llm.delay)
        self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", content=f"reply {self.n}")))
