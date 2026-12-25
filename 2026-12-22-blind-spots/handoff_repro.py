"""LiveKit Agents: a caller who says anything during the handoff announcement stays with the old agent.
Needs only livekit-agents 1.6 to 1.9. No keys, no models, no microphone. Takes about 10 s.

    python handoff_repro.py
"""
import asyncio
import logging
import time

from livekit import rtc
from livekit.agents import Agent, AgentSession, RunContext, function_tool, llm
from livekit.agents.voice import io

RATE = 24000


class Speaker(io.AudioOutput):
    """Plays silence in real time, so that there is speech to interrupt."""

    def __init__(self) -> None:
        super().__init__(label="speaker", capabilities=io.AudioOutputCapabilities(pause=False), sample_rate=RATE)
        self.start, self.pushed, self.timer = None, 0.0, None

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        await super().capture_frame(frame)
        if self.start is None:
            self.start, self.pushed = time.time(), 0.0
            self.on_playback_started(created_at=self.start)
        self.pushed += frame.duration

    def flush(self) -> None:
        super().flush()
        if self.start is not None:
            self.timer = asyncio.get_running_loop().call_later(self.start + self.pushed - time.time(), self.end, False)

    def clear_buffer(self) -> None:
        if self.start is not None:
            self.end(True)

    def end(self, cut: bool) -> None:
        if self.timer:
            self.timer.cancel()
        played, self.start = min(self.pushed, time.time() - self.start), None
        self.on_playback_finished(playback_position=played, interrupted=cut)


class NoLLM(llm.LLM):
    def chat(self, **kw):
        raise AssertionError("llm_node answers")


class Spoken(Agent):
    async def tts_node(self, text, model_settings):
        async for t in text:
            for _ in t.split():  # 0.3 s of silence per word
                yield rtc.AudioFrame(bytes(int(RATE * 0.3) * 2), RATE, 1, int(RATE * 0.3))


class Billing(Spoken):
    pass


class Desk(Spoken):
    fixed = False

    @function_tool
    async def to_billing(self, ctx: RunContext):
        """Hand over to billing."""
        if self.fixed:
            ctx.disallow_interruptions()
        await asyncio.sleep(0.5)
        return Billing(instructions=""), "Transferring."

    async def llm_node(self, chat_ctx, tools, model_settings):
        if "bill" in str([i for i in chat_ctx.items if i.type == "message" and i.role == "user"][-1].text_content):
            yield "Sure, I'm putting you through to our billing team now, please stay on the line."
            yield llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[
                llm.FunctionToolCall(name="to_billing", arguments="{}", call_id="c1")]))
        else:
            yield "You're welcome."


class FixedDesk(Desk):
    fixed = True


async def call(desk: type[Desk], caller_speaks: bool) -> str:
    session = AgentSession(llm=NoLLM())
    session.output.audio = Speaker()
    await session.start(desk(instructions=""))
    session.generate_reply(user_input="I have a question about my bill.")
    await asyncio.sleep(1.5)
    if caller_speaks:  # what a voice interruption does
        try:
            await session.interrupt()
        except RuntimeError:
            pass  # refused, because the tool disallowed it
        session.generate_reply(user_input="Okay, thanks.")
    await asyncio.sleep(7)
    out = [i.output for i in session.history.items if i.type == "function_call_output"]
    where = type(session.current_agent).__name__
    await session.aclose()
    return f"{where:8} tool output: {out}"


async def main() -> None:
    logging.getLogger("livekit").setLevel(logging.CRITICAL)
    names = ("caller stays quiet", "caller says 'Okay, thanks.'", "same, with ctx.disallow_interruptions()")
    for name, r in zip(names, await asyncio.gather(call(Desk, False), call(Desk, True), call(FixedDesk, True))):
        print(f"{name:42} ends with {r}")


if __name__ == "__main__":
    asyncio.run(main())
