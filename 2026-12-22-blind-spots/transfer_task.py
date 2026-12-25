"""A caller says "Okay, thanks." while a tool is on its way to LiveKit's own WarmTransferTask. Does the transfer start?

Real WarmTransferTask class, with only the dialling left out (on_enter waits 2 s and reports that a person picked up).

Real voices (Piper), LiveKit's Silero voice detection, Parakeet as ears, simulated clock. It has to be real audio: by default LiveKit throws
away what the caller says while the agent can't be interrupted, and scripted ears would miss that.

    python transfer_task.py agents/examples/warm-transfer/support_agent.py    # from a clone of livekit/agents

Five ways to write the tool:
  same reply         the model announces it and calls the tool, which awaits the task at once
  look-up first      the same, but the tool spends 3 s first (CRM note, opening hours)
  wait_for_playout   the same, but the tool first awaits ctx.wait_for_playout() so that the announcement finishes, as LiveKit's Doheny Surf Desk example does
  LiveKit's example  SupportAgent from examples/warm-transfer, loaded unchanged: the tool says "Please hold..." with allow_interruptions=False, then awaits the task
  example + words    the same file, but the model also says "Sure, I can do that for you, one moment." before it calls the tool, as models often do
each also with ctx.disallow_interruptions() as the tool's first line."""
import asyncio, json, logging, sys
from concurrent.futures import ProcessPoolExecutor

from livekit.agents import Agent, RunContext, function_tool, llm
from livekit.agents.beta.workflows import WarmTransferTask
from livekit.agents.beta.workflows.warm_transfer import WarmTransferResult

from blindspots import pipeline
from blindspots.run import AgentSession as SESSION, run_call, timeline

WAYS = ("same reply", "look-up first", "wait_for_playout", "LiveKit's example", "example + words")
SPEAKS = (0.0, 0.5, 1.0, 2.0, 3.0)
VOICES = (0, 100, 200, 300)
LOG: dict = {}


class Transfer(WarmTransferTask):
    async def on_enter(self) -> None:
        LOG["started"] = True
        await asyncio.sleep(2)
        LOG["connected"] = True
        if not self.done():
            self.complete(WarmTransferResult(human_agent_identity="human"))


def desk(way: str, fixed: bool):
    class Desk(Agent):
        def __init__(self, backend, phone) -> None:
            super().__init__(instructions="desk")
            self.phone = phone

        async def on_enter(self) -> None:
            self.session.say("Front desk, how can I help?")

        @function_tool
        async def to_person(self, ctx: RunContext) -> str:
            """Transfer to a person."""
            if fixed:
                ctx.disallow_interruptions()
            LOG["tool"] = True
            if way == "look-up first":
                await asyncio.sleep(3.0)
            if way == "wait_for_playout":
                await ctx.wait_for_playout()
            try:
                await Transfer("+15555550123", sip_trunk_id="none")
            except BaseException as e:
                LOG["error"] = f"{type(e).__name__}: {e}"[:160]
                raise
            LOG["returned"] = True
            return "connected"

        async def llm_node(self, chat_ctx, tools, model_settings):
            last = [i for i in chat_ctx.items if not (i.type == "message" and i.role == "system")][-1]
            if last.type == "function_call_output":
                yield "You're connected, goodbye." if last.output == "connected" else "Sorry, that didn't work."
            elif "person" in last.text_content:
                yield "Sure, I'm putting you through to somebody now, please stay on the line. "
                yield llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name="to_person", arguments="{}", call_id="c1")]))
            else:
                yield "You're welcome."

        async def on_caller_gone(self) -> None:
            await asyncio.sleep(0.2)
    return Desk


def one(a) -> dict:
    logging.disable(logging.CRITICAL)
    from blindspots import run
    from blindspots.realaudio import InlineLoop, kit
    way, fixed, keep, after, voice, path = a
    LOG.clear(); run.AgentSession = SESSION
    if keep:  # not the default: listen to the caller even while the agent can't be interrupted
        def session(**kw):
            kw["turn_handling"]["interruption"]["discard_audio_if_uninterruptible"] = False
            return SESSION(**kw)
        run.AgentSession = session
    if "example" in way:
        import livekit_example
        agent = livekit_example.desk(path, fixed, "words" in way)
    else:
        agent = desk(way, fixed)
    rules = [{"hear": "Sure|Please", "say": "Okay, thanks.", "during": True, "delay": after, "once": True}] if after is not None else []
    r = run_call({"rules": [*rules, {"hear": "Front desk", "say": "Can I talk to a person?", "once": True}, {"hear": "goodbye", "say": "Bye.", "once": True, "then_hangup": True}], "limit": 18.0},
                 mods={"Agent": agent, "pipeline": pipeline}, kit=kit(voice, True, "parakeet"), loop_type=InlineLoop)
    return dict(way=way, fixed=fixed, keep=keep, speaks=after, voice=voice, **{k: LOG.get(k, False) for k in ("tool", "started", "returned", "error")},
                output=[h["text"] for h in r["history"] if h["type"] == "output"], lines=[f"{t:.1f} {w}: {x}" for t, w, x in timeline(r)])


if __name__ == "__main__":
    import transfer_task  # not __main__: livekit_example.py shares its LOG
    path = sys.argv[1]
    jobs = [(w, f, k, s, v, path) for w in WAYS for f, k in ((False, False), (True, False), *(((False, True),) if "example" in w else ()), (True, True)) for s in (None, *SPEAKS) for v in VOICES]
    with ProcessPoolExecutor(4) as ex:
        out = list(ex.map(transfer_task.one, jobs))
    json.dump(out, open("transfer_task.json", "w"), indent=1)
    for w, f, k in dict.fromkeys(j[:3] for j in jobs):
        x = [o for o in out if (o["way"], o["fixed"], o["keep"]) == (w, f, k)]
        print(f"{w:18} {'fixed, hears all' if f and k else 'fixed' if f else 'hears all' if k else 'as is':17}", *(f"{s}: {sum(o['returned'] for o in x if o['speaks'] == s)}/{len(VOICES)}" + ("" if all(o["tool"] for o in x if o["speaks"] == s) else f" (tool never called {sum(not o['tool'] for o in x if o['speaks'] == s)})") for s in (None, *SPEAKS)))
    for o in [o for o in out if not o["returned"]][:2]: print("", o["way"], o["speaks"], o["error"], o["output"], *o["lines"], sep="\n")
