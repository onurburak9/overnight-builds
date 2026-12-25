import asyncio
import pytest
from livekit.agents import Agent, RunContext, UserInputTranscribedEvent, function_tool
from livekit.agents.beta.workflows import WarmTransferTask
from livekit.agents.beta.workflows.warm_transfer import WarmTransferResult
from handoff_check import run_all
from handoff_listen import switch


class Billing(Agent):
    def __init__(self): super().__init__(instructions="billing")


class Transfer(WarmTransferTask):
    async def on_enter(self):
        await asyncio.sleep(1)
        self.complete(WarmTransferResult(human_agent_identity="human"))


def desk(fixed):
    class Desk(Agent):
        def __init__(self): super().__init__(instructions="desk")

        async def on_enter(self): self.session.say("Hello, how can I help you today?")

        @function_tool
        async def to_billing(self, ctx: RunContext):
            """Billing."""
            if fixed: ctx.disallow_interruptions()
            return Billing(), "Transferring."

        @function_tool
        async def to_person(self, ctx: RunContext):
            """Person."""
            if fixed: ctx.disallow_interruptions()
            await ctx.wait_for_playout()
            await Transfer("+15555550123", sip_trunk_id="none")
            return "connected"
    return Desk()


@pytest.mark.parametrize("tool, good", [("to_billing", lambda r: type(r["agent"]) is Billing), ("to_person", lambda r: r["outputs"] == ["connected"])])
def test_the_line_is_what_saves_it(tool, good):
    plain, fixed = run_all(lambda: desk(False), tool), run_all(lambda: desk(True), tool)
    assert all(r["called"] for r in plain + fixed)
    assert [good(r) for r in plain] == [True, False, False, False]
    assert [r["heard"] for r in plain] == [None, True, True, True]
    assert all(good(r) for r in fixed), fixed
    assert all(r["settled"] and r["in_time"] in (None, True) for r in plain + fixed)
    assert [r["heard"] for r in fixed] == [None, False, False, False]


def test_before_the_tool_call_arrives_no_line_helps():
    r = run_all(lambda: desk(True), "to_billing", at=(0.5,), call_after=2.0)[0]
    assert not r["called"] and type(r["agent"]) is not Billing


def test_a_remark_after_the_handoff_proves_nothing_and_says_so():
    r = run_all(lambda: desk(False), "to_billing", at=(1.8,), says="Okay.")[0]
    assert type(r["agent"]) is Billing and r["in_time"] is False


def test_mistakes_are_loud_and_leave_nothing_patched():
    before = Agent.llm_node, Agent.tts_node, Agent.default.llm_node
    with pytest.raises(ValueError, match="no tool 'nope'"):
        run_all(lambda: desk(False), "nope", at=(None,))
    one = desk(False)
    with pytest.raises(ValueError, match="new agent"):
        run_all(lambda: one, "to_billing")
    assert before == (Agent.llm_node, Agent.tts_node, Agent.default.llm_node)


def test_an_agent_that_calls_the_default_node_and_brings_its_own_model():
    class Own(type(desk(False))):
        async def llm_node(self, chat_ctx, tools, model_settings):
            async for x in Agent.default.llm_node(self, chat_ctx, tools, model_settings):
                yield x
    assert type(run_all(Own, "to_billing", at=(None,))[0]["agent"]) is Billing


def test_switching_inside_the_tool_survives():
    class Switch(Agent):
        def __init__(self): super().__init__(instructions="desk")

        @function_tool
        async def to_billing(self, ctx: RunContext):
            """Billing."""
            await asyncio.sleep(1)
            self.session.update_agent(Billing())
            return "Transferring."
    r = run_all(Switch, "to_billing")
    assert all(type(x["agent"]) is Billing for x in r), r
    assert [x["heard"] for x in r] == [None, True, True, True]


class Listens(Agent):
    def __init__(self): super().__init__(instructions="desk")

    @function_tool
    async def to_billing(self, ctx: RunContext):
        """Billing."""
        return await switch(ctx, Billing)

    @function_tool
    async def updates(self, ctx: RunContext):
        """Billing, after a progress note."""
        await ctx.update("One moment.")
        return Billing()

    @function_tool
    async def updates_and_switches(self, ctx: RunContext):
        """The same, switching inside the tool."""
        await ctx.update("One moment.")
        await asyncio.sleep(0.5)
        self.session.update_agent(Billing())


def test_thanks_still_goes_through_when_only_the_transcript_interrupted(monkeypatch):
    def missed(session, state):  # voice detection missed it, so LiveKit sends the transcript and then interrupts
        if state == "speaking":
            session.emit("user_input_transcribed", UserInputTranscribedEvent(transcript="Okay, thanks.", is_final=True))
    monkeypatch.setattr("handoff_check._user_state", missed)
    assert all(type(x["agent"]) is Billing for x in run_all(Listens, "to_billing"))


@pytest.mark.parametrize("remark, goes", [("Okay, thanks.", True), ("Wait, not billing.", False)])
def test_a_tool_that_listens_gets_the_remark(remark, goes):
    r = run_all(Listens, "to_billing", remark=remark)
    assert [type(x["agent"]) is Billing for x in r] == [True] + [goes] * 3, r


def test_an_agent_returned_after_ctx_update_is_dropped_even_in_silence():
    assert not any(type(x["agent"]) is Billing for x in run_all(Listens, "updates"))
    assert all(type(x["agent"]) is Billing for x in run_all(Listens, "updates_and_switches"))


def test_an_agent_that_calls_its_model_directly_is_told_so():
    class Direct(Listens):
        async def llm_node(self, chat_ctx, tools, model_settings):
            async with self.session.llm.chat(chat_ctx=chat_ctx, tools=tools) as s:
                async for c in s: yield c
    with pytest.raises(RuntimeError, match="calls its model directly"):
        run_all(Direct, "to_billing", at=(None,))


def test_a_silent_tool_call_leaves_nothing_to_talk_over():
    r = run_all(lambda: desk(False), "to_billing", says="")
    assert all(type(x["agent"]) is Billing and x["in_time"] is not True for x in r), r
