"""A regression test for your own LiveKit handoff or transfer tool: does it survive a caller who says "Okay, thanks"?

One file, needs only livekit-agents 1.x. No keys, no models, no audio device. Your agent's class and tools run as they are; the
model's reply, the voice and the caller are replaced. Runs in real time, about 10 s for all four calls.

    from handoff_check import run_all

    def test_billing_handoff():
        r = run_all(lambda: FrontDesk(), tool="transfer_to_billing")   # no remark, then a remark 0.5, 1.5 and 2.5 s in
        assert all(type(x["agent"]).__name__ == "Billing" for x in r), r

Each result:
  agent    who has the call at the end (a tool that runs a task may still be in it)
  outputs  what the tool returned to the model
  called   False when the caller spoke before the model got to the tool call: then no tool runs, and no line in the tool can help
  heard    True when the remark interrupted the agent; False when it fell in speech that can't be interrupted, which LiveKit ignores by default;
           None when there was no remark, also because nothing was said for 10 s, so there was nothing to talk over
  in_time  False when the tool was already done before the remark: that call proves nothing
  settled  False when the call was still busy after `wait` seconds

Limits. The first agent's on_enter is skipped, so set up what the tool needs in __init__. Models, voices and detectors given to an agent
are replaced, also by an agent that overrides llm_node and calls Agent.default. The caller interrupts the way voice detection does, so
min_words, manual turn detection, whether the next agent gets the caller's words, on_user_turn_completed and the adaptive model's opinion play no part.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Callable
from unittest import mock

from livekit import rtc
from livekit.agents import Agent, AgentSession, UserInputTranscribedEvent, llm, tts
from livekit.agents.voice import io
from livekit.agents.voice.agent_activity import AgentActivity

RATE = 24000
SAYS = "Sure, I'm putting you through now, please stay on the line. "


NO_MODEL = "this agent calls its model directly instead of through Agent.default.llm_node, which handoff_check can't replace"


class _Speaker(io.AudioOutput):
    """Plays silence in real time, so that there is speech to talk over."""

    def __init__(self) -> None:
        super().__init__(label="speaker", capabilities=io.AudioOutputCapabilities(pause=False), sample_rate=RATE)
        self.start, self.pushed, self.timer, self.started = None, 0.0, None, asyncio.Event()

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        await super().capture_frame(frame)
        if self.start is None:
            self.start, self.pushed = time.time(), 0.0
            self.started.set()
            self.on_playback_started(created_at=self.start)
        self.pushed += frame.duration

    def flush(self) -> None:
        super().flush()
        if self.start is not None:
            self.timer = asyncio.get_running_loop().call_later(max(0.0, self.start + self.pushed - time.time()), self._end, False)

    def clear_buffer(self) -> None:
        if self.start is not None:
            self._end(True)

    def _end(self, cut: bool) -> None:
        if self.timer:
            self.timer.cancel()
        if self.start is not None:
            played, self.start = min(self.pushed, time.time() - self.start), None
            self.on_playback_finished(playback_position=played, interrupted=cut)


class _LLM(llm.LLM):
    used = False

    def chat(self, **kw):
        self.used = True
        raise AssertionError(NO_MODEL)


class _TTS(tts.TTS):
    def __init__(self) -> None:
        super().__init__(capabilities=tts.TTSCapabilities(streaming=True), sample_rate=RATE, num_channels=1)

    def synthesize(self, text, **kw):
        raise AssertionError("tts_node makes the audio")


async def _silence(self, text, model_settings):
    async for piece in text:
        for _ in piece.split():  # 0.3 s a word
            yield rtc.AudioFrame(bytes(int(RATE * 0.3) * 2), RATE, 1, int(RATE * 0.3))


_SCRIPT: dict = {}  # session -> [what the model says and calls], then nothing
_CALLED: set = set()  # sessions whose model got as far as the tool call
_on = False


async def _model(self, chat_ctx, tools, model_settings):
    script = _SCRIPT.get(self.session)
    if not script:
        yield "All right."
        return
    says, call, call_after = script.pop()
    if says:
        yield says
    await asyncio.sleep(call_after)
    _CALLED.add(self.session)
    yield llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[call]))


@contextlib.contextmanager
def _stand_ins(agents: list[Agent]):
    """The agent's class has no greeting while this is on, so a tool that goes back to the same class shows none either."""
    global _on
    if _on:
        raise RuntimeError("already running: use run_all or run_all_async for calls side by side")
    _on, logger = True, logging.getLogger("livekit")
    level = logger.level
    logger.setLevel(logging.CRITICAL)
    try:
        with _patches(agents):
            yield
    finally:
        _on = False
        logger.setLevel(level)


@contextlib.contextmanager
def _patches(agents: list[Agent]):
    with mock.patch.object(Agent, "llm_node", _model), mock.patch.object(Agent, "tts_node", _silence), contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(Agent.default, "llm_node", staticmethod(_model)))
        stack.enter_context(mock.patch.object(Agent.default, "tts_node", staticmethod(_silence)))
        for name in ("llm", "tts", "stt", "vad"):  # an agent's own plugins would connect
            stack.enter_context(mock.patch.object(AgentActivity, name, property(lambda a, n=name: getattr(a._session, n))))
        for cls in {type(a) for a in agents}:
            stack.enter_context(mock.patch.object(cls, "on_enter", _nothing))
        yield


async def _call(agent: Agent, tool: str, args: dict | None, says: str, at: float | None, remark: str, wait: float, call_after: float, session_args: dict) -> dict:
    session = AgentSession(**{**session_args, "llm": _LLM(), "tts": _TTS()})
    _SCRIPT[session] = [(says, llm.FunctionToolCall(name=tool, arguments=json.dumps(args or {}), call_id="call_1"), call_after)]
    session.output.audio = _Speaker()
    try:
        await session.start(agent)
        known = llm.ToolContext([*session.tools, *agent.tools]).function_tools
        if tool not in known:
            raise ValueError(f"{type(agent).__name__} has no tool {tool!r}; it has {sorted(known)}")
        session.generate_reply(user_input="Please go ahead.")
        heard = in_time = None
        if at is not None:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(session.output.audio.started.wait(), 10)
        if at is not None and session.output.audio.started.is_set():
            await asyncio.sleep(at)
            in_time = session.current_agent is agent and not any(i.type == "function_call_output" for i in session.history.items)
            try:
                _user_state(session, "speaking")
                cut = session.interrupt()
                heard = True
                await cut
            except RuntimeError:  # the agent is saying something that can't be interrupted
                heard = False
            if heard:  # a tool may be listening, like switch() in handoff_listen.py
                await asyncio.sleep(0.5)
            _user_state(session, "listening")
            if heard:
                await asyncio.sleep(0.2)
                session.emit("user_input_transcribed", UserInputTranscribedEvent(transcript=remark, is_final=True))
                await asyncio.sleep(0.3)
                with contextlib.suppress(RuntimeError):  # the handoff is already under way: LiveKit drops the remark
                    session.generate_reply(user_input=remark)
        end, quiet, settled = time.monotonic() + wait, 0.0, False
        while time.monotonic() < end and not settled:
            await asyncio.sleep(0.1)
            busy = session.current_speech is not None or session in _CALLED and not any(i.type == "function_call_output" for i in session.history.items)
            quiet = 0.0 if busy else quiet + 0.1
            settled = quiet >= 1.5
        if session.llm.used:
            raise RuntimeError(NO_MODEL)
        items, now, called = list(session.history.items), session.current_agent, session in _CALLED
    finally:
        del _SCRIPT[session]
        _CALLED.discard(session)
        await session.aclose()
    return dict(at=at, agent=now, outputs=[i.output for i in items if i.type == "function_call_output"], called=called, heard=heard, in_time=in_time, settled=settled)


async def remark_during(agent: Agent, tool: str, args: dict | None = None, *, says: str = SAYS, at: float | None = 1.5, remark: str = "Okay, thanks.", wait: float = 20.0, call_after: float = 0.0, **session_args) -> dict:
    """Ask for `tool`; the model says `says` and calls it; the caller says `remark` `at` seconds after the first word is heard (None: stays quiet).
    call_after: seconds between the model's words and its tool call, which a real model streams last. session_args go to AgentSession, for example userdata=..."""
    with _stand_ins([agent]):
        return await _call(agent, tool, args, says, at, remark, wait, call_after, session_args)


def _user_state(session: AgentSession, state: str) -> None:
    session._update_user_state(state)


async def _nothing(self) -> None: ...


async def run_all_async(make: Callable[[], Agent], tool: str, args: dict | None = None, at: tuple = (None, 0.5, 1.5, 2.5), *, says: str = SAYS, remark: str = "Okay, thanks.", wait: float = 20.0,
                        call_after: float = 0.0, make_userdata: Callable[[], object] | None = None, **session_args) -> list[dict]:
    """The same call at several moments, side by side, so it takes as long as one. make() and make_userdata() return new objects each time."""
    agents = [make() for _ in at]
    if len({id(a) for a in agents}) < len(agents):
        raise ValueError("make() must return a new agent each time")
    with _stand_ins(agents):
        return await asyncio.gather(*(_call(g, tool, args, says, a, remark, wait, call_after, session_args | ({"userdata": make_userdata()} if make_userdata else {})) for g, a in zip(agents, at)))


def run_all(*args, **kwargs) -> list[dict]:
    """run_all_async for ordinary tests. Under pytest-asyncio, await run_all_async instead."""
    return asyncio.run(run_all_async(*args, **kwargs))
