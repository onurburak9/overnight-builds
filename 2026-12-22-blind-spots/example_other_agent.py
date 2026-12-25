"""voicechecks.py on a different agent: a parcel line whose speaker reports cut-off speech as fully played.

    python example_other_agent.py

Same LiveKit AgentSession, another agent, no clinic code. The tool calls are right in both runs; only the
recording shows that the caller never heard the collection code the history says was given."""
import asyncio

from livekit.agents import Agent

from blindspots import pipeline
from blindspots.run import run_call, timeline
from voicechecks import Turn, clock, mirror, words


class ParcelAgent(Agent):
    def __init__(self, backend, phone) -> None:
        super().__init__(instructions="Parcel line. Code runs the call.")
        self.phone, self.told = phone, False

    async def on_enter(self) -> None:
        self.session.say("Parcel line, what is your postcode?")

    async def llm_node(self, chat_ctx, tools, model_settings):
        if not self.told:
            self.told = True
            yield "Your parcel is at the corner shop on Mill Lane, open until eight. Your collection code is seven four two nine. Anything else?"
        else:
            yield "Thanks for calling. Goodbye."
            asyncio.get_running_loop().call_later(4, lambda: asyncio.ensure_future(self.phone.hang_up()))

    async def on_caller_gone(self) -> None:
        await asyncio.sleep(0.5)


class BrokenSpeaker(pipeline.Speaker):
    def clear_buffer(self) -> None:
        if self.phone.busy:
            pushed = self.phone.pushed
            self.phone.clear()
            self._drained(pushed)  # "all of it was played"


class Fixed:
    Speaker = pipeline.Speaker


class Broken:
    Speaker = BrokenSpeaker


CALL = {"rules": [{"hear": "postcode", "say": "E 5 9 Q R.", "once": True},
                  {"hear": "corner shop on Mill", "say": "Oh great, I know that one, thank you.", "during": True}]}


def check(speaker) -> tuple[list[str], list[str]]:
    r = run_call(CALL, mods={"Agent": ParcelAgent, "pipeline": speaker})
    turns, lines = [], [x for x in timeline(r) if x[1] in ("agent", "caller")]
    for t, who, text in lines:
        turns.append(Turn(who, t, t + 0.35 * len(words(text)), text))  # use real end times when you have them
    said = [h["text"] for h in r["history"] if h["type"] == "assistant"]
    return clock(turns), mirror(said, [t.text for t in turns if t.who == "agent"])


if __name__ == "__main__":
    for name, speaker in (("working speaker", Fixed), ("broken speaker", Broken)):
        c, m = check(speaker)
        print(f"{name}:\n  clock  {c or 'ok'}\n  mirror {m or 'ok'}")
