"""A caller says "Okay, thanks." while the agent announces a transfer. Does the LiveKit handoff still happen?

    python handoff_with_audio.py [real]    # simulated speech; "real" uses the ordinary clock

The tool returns the next agent, the documented way. Three versions: as documented, with ctx.disallow_interruptions()
as the tool's first line, and with session.update_agent() called in the tool."""
import asyncio, json, logging, sys
from concurrent.futures import ProcessPoolExecutor

from livekit.agents import Agent, RunContext, function_tool, llm

from blindspots import pipeline
from blindspots.run import run_call, timeline

WAYS = ("as documented", "disallow_interruptions", "update_agent in the tool")
DONE: dict = {}


class Billing(Agent):
    def __init__(self, phone) -> None:
        super().__init__(instructions="billing")
        self.phone = phone

    async def on_enter(self) -> None:
        DONE["billing"] = True
        self.session.say("Billing, how can I help?")

    async def llm_node(self, chat_ctx, tools, model_settings):
        yield "Goodbye."


def desk(way: str, secs: float):
    class Desk(Agent):
        def __init__(self, backend, phone) -> None:
            super().__init__(instructions="desk")
            self.phone = phone

        async def on_enter(self) -> None:
            self.session.say("Front desk, how can I help?")

        @function_tool
        async def to_billing(self, ctx: RunContext):
            """Hand over to billing."""
            if way == WAYS[1]:
                ctx.disallow_interruptions()
            await asyncio.sleep(secs)
            if way == WAYS[2]:
                self.session.update_agent(Billing(self.phone))
                return "Transferring."
            return Billing(self.phone), "Transferring."

        async def llm_node(self, chat_ctx, tools, model_settings):
            last = [i for i in chat_ctx.items if not (i.type == "message" and i.role == "system")][-1]
            if last.type == "message" and "about my bill" in last.text_content:
                yield "Sure, I'm putting you through to our billing team now, please stay on the line. "
                yield llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[
                    llm.FunctionToolCall(name="to_billing", arguments="{}", call_id="c1")]))
            else:
                yield "You're welcome."

        async def on_caller_gone(self) -> None:
            await asyncio.sleep(0.2)
    return Desk


def one(a) -> dict:
    logging.disable(logging.CRITICAL)
    way, secs, after, real = a
    DONE.clear()
    rules = [{"hear": "billing team", "say": "Okay, thanks.", "during": True, "delay": after, "once": True}] if after is not None else []
    r = run_call({"rules": [*rules, {"hear": "Front desk", "say": "I have a question about my bill.", "once": True}, {"hear": "Billing, how", "say": "Goodbye.", "once": True, "then_hangup": True}], "limit": 30.0},
                 mods={"Agent": desk(way, secs), "pipeline": pipeline}, real_time=real)
    return dict(way=way, tool_s=secs, speaks=after, handed_over="billing" in DONE, output=[h["text"] for h in r["history"] if h["type"] == "output"],
                lines=[f"{t:.1f} {w}: {x}" for t, w, x in timeline(r)])


if __name__ == "__main__":
    real = "real" in sys.argv
    jobs = [(w, s, a, real) for w in WAYS for s in (0.2, 1.0, 3.0) for a in (None, 0.1, 1.0, 2.5)]
    with ProcessPoolExecutor(18 if real else 3) as ex:
        out = list(ex.map(one, jobs))
    json.dump(out, open("handoff_real.json" if real else "handoff.json", "w"), indent=1)
    for w in WAYS:
        for s in (0.2, 1.0, 3.0):
            print(f"{w:26} tool {s} s ", *(f"| {o['speaks']}: {'moved' if o['handed_over'] else 'STUCK'}" for o in out if (o["way"], o["tool_s"]) == (w, s)))
    for o in [o for o in out if not o["handed_over"]][:1]: print("\n".join(o["lines"]), o["output"])
