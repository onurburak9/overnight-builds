"""LiveKit's own warm-transfer example, for transfer_task.py.

The SupportAgent class is loaded unchanged from a clone of livekit/agents. Only three things around it are replaced: the language model
(the chain below calls the tool when asked), the dialling (a person picks up after 2 s), and the voices.

    git clone --depth 1 -b livekit-agents@1.9.7 https://github.com/livekit/agents.git
"""
import asyncio, sys, types

from livekit.agents import llm

from transfer_task import LOG, Transfer


FIX = (("async def transfer_to_human(self) -> None:", "async def transfer_to_human(self, context: RunContext) -> None:"),
       ('logger.info("tool called to transfer to human")', "context.disallow_interruptions()"), ("import (\n    Agent,", "import (\n    RunContext,\n    Agent,"))


def example(path: str, fixed: bool):
    """The example's module, with its noise filter (a hosted extra, used only in start_session) stubbed. fixed: with the one-line fix in the tool."""
    import livekit.plugins
    livekit.plugins.noise_cancellation = sys.modules["livekit.plugins.noise_cancellation"] = types.ModuleType("noise_cancellation")
    src = open(path).read()
    for old, new in FIX if fixed else ():
        assert src.count(old) == 1, old
        src = src.replace(old, new)
    mod = types.ModuleType("support_agent"); exec(compile(src, path, "exec"), mod.__dict__)
    return mod.SupportAgent


def desk(path: str, fixed: bool, words: bool):
    Support = example(path, fixed)

    class Desk(Support):
        def __init__(self, backend, phone) -> None:
            super().__init__()
            self.phone = phone

        async def on_enter(self) -> None:
            self.session.say("Front desk, how can I help?")

        async def _start_transfer(self):
            LOG["tool"] = True
            try:
                got = await Transfer("+15555550123", sip_trunk_id="none")
            except BaseException as e:
                LOG["error"] = f"{type(e).__name__}: {e}"[:160]
                raise
            LOG["returned"] = True
            return got

        async def llm_node(self, chat_ctx, tools, model_settings):
            last = [i for i in chat_ctx.items if not (i.type == "message" and i.role == "system")][-1]
            if last.type == "message" and "person" in last.text_content:
                if words:
                    yield "Sure, I can do that for you, one moment. "
                yield llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name="transfer_to_human", arguments="{}", call_id="c1")]))
            else:
                yield "You're welcome."

        async def on_caller_gone(self) -> None:
            await asyncio.sleep(0.2)
    return Desk
