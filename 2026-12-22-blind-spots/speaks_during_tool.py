"""Does your LiveKit agent survive a caller who speaks while a tool runs? Needs only livekit-agents; no audio, keys or models.

    python speaks_during_tool.py        # shows the fault and the fix on a tiny agent

To use it on your agent, copy speak_during() and call it with your own session, tool time and check.
"""
from __future__ import annotations

import asyncio
import json
import logging

from livekit.agents import Agent, AgentSession, RunContext, function_tool, llm


async def speak_during(session: AgentSession, first: str, interjection: str, after: float, settle: float) -> None:
    """Say `first`, then `interjection` `after` seconds later, the way a caller's speech would: it interrupts and asks for a reply."""
    session.generate_reply(user_input=first, input_modality="audio")
    await asyncio.sleep(after)
    session.interrupt()
    session.generate_reply(user_input=interjection, input_modality="audio")
    await asyncio.sleep(settle)


# ---- a tiny agent where code decides each step -------------------------------------------------------------------------
class NoLLM(llm.LLM):
    def chat(self, **kw):
        raise AssertionError("the code decides; no model is called")


class Clinic(Agent):
    save_in_tool = False

    def __init__(self, seconds: float) -> None:
        super().__init__(instructions="")
        self.seconds, self.slots = seconds, []

    @function_tool
    async def find_slots(self, ctx: RunContext, day: str) -> str:
        """Open times on a day."""
        await asyncio.sleep(self.seconds)
        slots = ["13:00", "16:15"]
        if self.save_in_tool:
            self.slots = slots
        return json.dumps(slots)

    async def llm_node(self, chat_ctx, tools, model_settings):
        last = [i for i in chat_ctx.items if not (i.type == "message" and i.role == "system")][-1]
        if last.type == "function_call_output":
            self.slots = json.loads(last.output)  # skipped when the caller has spoken
            yield f"I have {' or '.join(self.slots)}."
        elif "Friday" in last.text_content:
            yield llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[
                llm.FunctionToolCall(name="find_slots", arguments='{"day": "Friday"}', call_id="c1")]))
        else:
            yield "One moment."


class Fixed(Clinic):
    save_in_tool = True


async def slots_after(agent: Clinic, after: float | None) -> list[str]:
    session = AgentSession(llm=NoLLM())
    await session.start(agent)
    if after is None:
        session.generate_reply(user_input="Friday, please.")
        await asyncio.sleep(agent.seconds + 0.5)
    else:
        await speak_during(session, "Friday, please.", "Okay, I'll wait.", after, settle=agent.seconds + 0.5)
    await session.aclose()
    return agent.slots


async def main() -> None:
    logging.getLogger("livekit").setLevel(logging.CRITICAL)
    names, makers = ("saved in the reply", "saved in the tool"), (Clinic, Fixed)
    for after in (None, 0.3, 1.0):
        got = await asyncio.gather(*(slots_after(m(1.5), after) for m in makers))
        print("caller stays quiet      " if after is None else f"caller speaks at {after} s  ", *(f"| {n}: {'ok  ' if g else 'LOST'}" for n, g in zip(names, got)))


if __name__ == "__main__":
    asyncio.run(main())
