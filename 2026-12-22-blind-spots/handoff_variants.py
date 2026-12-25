"""python handoff_variants.py: the cancelled handoff in other shapes, simulated time. Writes handoff_variants.json.

- silent: no announcement, the tool just runs          - say in tool: session.say(...) inside the tool, not awaited
- say, awaited: await session.say(...) inside the tool - announce: the shape in handoff_with_audio.py
- words, then say: as "say, awaited", but the model first says "Sure, I can help you with that right now." """
import asyncio, json, logging
from concurrent.futures import ProcessPoolExecutor
from livekit.agents import RunContext, function_tool, llm
from blindspots import pipeline
from blindspots.run import run_call, timeline
import handoff_with_audio as h

LINE = "Sure, I'm putting you through to our billing team now, please stay on the line. "
SHAPES = ("announce", "silent", "say in tool", "say, awaited", "words, then say")


def desk(shape: str, secs: float, fix: bool):
    base = h.desk(h.WAYS[0], secs)

    class Desk(base):
        @function_tool
        async def to_billing(self, ctx: RunContext):
            """Hand over to billing."""
            if fix:
                ctx.disallow_interruptions()
            if shape == "say in tool":
                self.session.say(LINE)
            if shape in ("say, awaited", "words, then say"):
                await self.session.say(LINE)
            await asyncio.sleep(secs)
            return h.Billing(self.phone), "Transferring."

        async def llm_node(self, chat_ctx, tools, model_settings):
            last = [i for i in chat_ctx.items if not (i.type == "message" and i.role == "system")][-1]
            if last.type == "message" and "bill" in last.text_content:
                if shape == "announce":
                    yield LINE
                if shape == "words, then say":
                    yield "Sure, I can help you with that right now. "
                yield llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[
                    llm.FunctionToolCall(name="to_billing", arguments="{}", call_id="c1")]))
            else:
                yield "You're welcome."
    return Desk


def one(a):
    logging.disable(logging.CRITICAL)
    shape, secs, at, fix = a
    h.DONE.clear()
    # the caller speaks `at` seconds after finishing their question, whatever the agent is doing
    rules = [{"hear": "Front desk", "parts": [("I have a question about my bill.", at), ("Okay, thanks.", 0)] if at else [("I have a question about my bill.", 0)], "once": True},
             {"hear": "Billing, how", "say": "Goodbye.", "once": True, "then_hangup": True}]
    r = run_call({"rules": rules, "limit": 40.0}, mods={"Agent": desk(shape, secs, fix), "pipeline": pipeline})
    return dict(shape=shape, tool_s=secs, at=at, fix=fix, handed_over="billing" in h.DONE, output=[x["text"] for x in r["history"] if x["type"] == "output"], lines=[f"{t:.1f} {w}: {x}" for t, w, x in timeline(r)])


if __name__ == "__main__":
    jobs = [(s, t, a, f) for s in SHAPES for f in (False, True) for t in (1.0, 3.0) for a in (None, 1.6, 2.5, 3.5, 4.5)]
    with ProcessPoolExecutor(3) as ex: out = list(ex.map(one, jobs))
    json.dump(out, open("handoff_variants.json", "w"), indent=1)
    for s in SHAPES:
        for f in (False, True):
            for t in (1.0, 3.0): print(f"{s:13} {'disallow' if f else 'plain':9} tool {t} s ", *(f"| {o['at']}: {'moved' if o['handed_over'] else 'STUCK'}" for o in out if (o["shape"], o["fix"], o["tool_s"]) == (s, f, t)))
    for o in out:
        if not o["handed_over"] and o["shape"] != "announce": print(o["shape"], o["tool_s"], o["at"], o["fix"], o["output"], *o["lines"], sep="\n   "); break
