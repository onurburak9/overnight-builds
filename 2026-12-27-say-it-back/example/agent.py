"""A small phone agent that takes a callback number and a surname with SayItBackTask. LiveKit Agents 1.8+, LiveKit Inference for every model.

    pip install "livekit-agents>=1.8" names prometheus_client
    export LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=...      # a test project
    python -m example.agent console            # talk to it on this machine; "dev" to answer calls

The model decides when a number or a name is needed. From there fixed rules take over until the value is settled, so no model ever repeats, fixes or
invents a digit. The second recogniser listens only while a value is being collected: at $0.0025 to $0.0095 a minute that is about a tenth of a cent
for a quarter of a minute. Pick two from different makers, so that they make different mistakes.
"""
import time
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, RunContext, cli, function_tool, inference
from prometheus_client import Counter, Histogram
from evals.name_list import load
from sayback.livekit_task import SayItBackTask

MAIN, SECOND = "deepgram/nova-3", "assemblyai/universal-streaming"
VALUES = Counter("sayback_values", "Values collected, by how they were settled", ["kind", "status", "second"])        # second="missed" means the second recogniser was late: the read-back hides it
SECONDS = Histogram("sayback_seconds", "Seconds from the first question to the result", ["kind"], buckets=(3, 5, 8, 12, 20, 30, 45, 60, 90))
NAMES = load()                                                # US surnames and first names; only decides what to ask


class Intake(Agent):
    def __init__(self, second=None) -> None:
        super().__init__(instructions="You take messages for a repair shop. Be brief. Get a callback number with take_number and a surname with take_name. "
                                      "Never repeat or spell a number or a name yourself: the tools have already checked it with the caller.")
        self._second = second or inference.STT(SECOND, language="en")

    async def on_enter(self) -> None:
        self.session.generate_reply(instructions="Greet the caller and ask how you can help.")

    async def _take(self, kind: str, **kw) -> str:
        t = time.monotonic(); r = await SayItBackTask(kind=kind, policy="second+ask", second=self._second, keep_history=False, **kw)
        VALUES.labels(kind, r.status, r.second).inc(); SECONDS.labels(kind).observe(time.monotonic() - t)
        if r.status == "unresolved": return "Not settled after two tries. Say a person will call back on the number they are calling from. Don't guess."
        self.session.userdata[kind] = r.value                  # your code reads the value here, not from what the model says
        return "Saved and checked with the caller. Go on without repeating it."

    @function_tool
    async def take_number(self, ctx: RunContext) -> str:
        """Collect the caller's ten-digit callback number. Asks and checks by itself."""
        return await self._take("digits", length=10)

    @function_tool
    async def take_name(self, ctx: RunContext) -> str:
        """Collect the caller's surname, spelled. Asks and checks by itself."""
        return await self._take("name", known=NAMES)


server = AgentServer()


@server.rtc_session()
async def entry(ctx: JobContext) -> None:
    session = AgentSession(userdata={}, stt=inference.STT(MAIN, language="en"), llm=inference.LLM("openai/gpt-4.1-mini"), tts=inference.TTS("cartesia/sonic-3"))
    await session.start(Intake(), room=ctx.room)


if __name__ == "__main__":
    cli.run_app(server)
