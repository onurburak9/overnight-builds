"""Does a tool that awaits an AgentTask survive "Okay, thanks." during the announcement? Real time, needs only livekit-agents and handoff_repro.py."""
import asyncio, logging
from livekit.agents import AgentSession, AgentTask, RunContext, function_tool, llm, tts
from handoff_repro import NoLLM, Speaker, Spoken

LOG: dict = {}


class NoTTS(tts.TTS):
    def __init__(self) -> None:
        super().__init__(capabilities=tts.TTSCapabilities(streaming=True), sample_rate=24000, num_channels=1)

    def synthesize(self, text, **kw):
        raise AssertionError("tts_node makes the audio")


class GetEmail(AgentTask[str]):
    def __init__(self) -> None:
        super().__init__(instructions="")

    tts_node = Spoken.tts_node

    async def on_enter(self) -> None:
        LOG["entered"] = True
        self.session.say("What is your email?")

    async def llm_node(self, chat_ctx, tools, model_settings):
        text = [i for i in chat_ctx.items if i.type == "message" and i.role == "user"][-1].text_content
        LOG.setdefault("task heard", []).append(text)
        if "at" in text.split():
            self.complete(text)
        else:
            yield "And your email?"


class Desk(Spoken):
    fixed = False

    @function_tool
    async def take_email(self, ctx: RunContext) -> str:
        """Ask for the email."""
        if self.fixed:
            ctx.disallow_interruptions()
        await asyncio.sleep(0.5)
        LOG["result"] = await GetEmail()
        return LOG["result"]

    async def llm_node(self, chat_ctx, tools, model_settings):
        last = [i for i in chat_ctx.items if not (i.type == "message" and i.role == "system")][-1]
        if last.type == "function_call_output":
            yield "Thanks, got it."
        elif "bill" in last.text_content:
            yield "Sure, I just need to take your email address first, one moment please."
            yield llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name="take_email", arguments="{}", call_id="c1")]))
        else:
            yield "You're welcome."


class FixedDesk(Desk):
    fixed = True


async def call(desk, at: float | None) -> dict:
    LOG.clear()
    s = AgentSession(llm=NoLLM(), tts=NoTTS()); s.output.audio = Speaker()
    await s.start(desk(instructions=""))
    s.generate_reply(user_input="I have a question about my bill.")
    await asyncio.sleep(at or 1.5)
    if at:
        try: await s.interrupt()
        except RuntimeError: pass
        try: s.generate_reply(user_input="Okay, thanks.")
        except RuntimeError as e: LOG["remark refused"] = str(e)[:60]
    await asyncio.sleep(9)
    s.generate_reply(user_input="jo dot lee at example dot com")
    await asyncio.sleep(5)
    r = dict(LOG, now=type(s.current_agent).__name__, history=[(i.role, i.text_content) if i.type == "message" else (i.type, getattr(i, "output", "")) for i in s.history.items])
    await s.aclose()
    return r

if __name__ == "__main__":
    import sys
    logging.getLogger("livekit").setLevel(logging.CRITICAL)
    print(sys.argv[1:], asyncio.run(call(FixedDesk if sys.argv[1] == "fixed" else Desk, float(sys.argv[2]) or None)))
