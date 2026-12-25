"""The two faults on the LiveKit Agents 2.0 beta (2.0.0b3, Rust core), whose API is different: VoiceSession, @agent.tool, session.llm_node.

    uv venv -p 3.12 v2 && uv pip install --prerelease=allow -p v2/bin/python livekit-agents==2.0.0b3 && v2/bin/python v2_beta.py

Real time. The speaker plays 20 ms frames of a tone; the "caller" interrupts through the session, as in speaks_during_tool.py."""
import asyncio, json, logging, time
import numpy as np
from livekit import rtc
from livekit.agents import Agent, FunctionCall, RunContext, VoiceSession, llm, tts
from livekit.agents.voice import io

RATE, WORD = 24000, 0.3


class NoLLM(llm.LLM):
    def chat(self, **kw):
        raise AssertionError("no model is called")


class NoTTS(tts.TTS):
    def __init__(self):
        super().__init__(capabilities=tts.TTSCapabilities(streaming=False), sample_rate=RATE, num_channels=1)

    def synthesize(self, text, **kw):
        raise AssertionError("tts_node makes the audio")


class Speaker(io.AudioOutput):
    def __init__(self):
        super().__init__(label="speaker", capabilities=io.AudioOutputCapabilities(pause=False), sample_rate=RATE)
        self.until, self.pushed, self.seg, self.timer = 0.0, 0.0, None, None

    async def capture_frame(self, frame):
        await super().capture_frame(frame)
        if self.seg is None:
            self.seg, self.t0, self.pushed = self.playback_segment, time.time(), 0.0
            self.on_playback_started(segment=self.seg, created_at=self.t0)
        self.pushed += frame.duration

    def flush(self):
        super().flush()
        if self.seg is not None:
            left = max(0.0, self.pushed - (time.time() - self.t0))
            self.timer = asyncio.get_running_loop().call_later(left, self._end, self.pushed, False)

    def clear_buffer(self):
        if self.seg is not None:
            self.timer and self.timer.cancel()
            self._end(min(self.pushed, time.time() - self.t0), True)

    def _end(self, pos, cut):
        seg, self.seg = self.seg, None
        self.on_playback_finished(segment=seg, playback_position=pos, interrupted=cut)


async def one(what: str, after, secs: float, fix: bool = False) -> dict:
    log, state = [], {}
    session = VoiceSession(vad=None, llm=NoLLM(), tts=NoTTS())
    desk, billing = Agent(instructions="desk", name="desk"), Agent(instructions="billing", name="billing")

    @billing.on_enter
    async def enter(ctx: RunContext):
        state["billing"] = True

    @desk.tool
    async def to_billing(ctx: RunContext):
        """Hand over to billing."""
        if fix: ctx.disallow_interruptions()
        await asyncio.sleep(secs)
        session.update_agent(billing)  # 2.0.0b3 refuses "return billing": no tool outcome for a handoff
        return "Transferring."

    @desk.tool
    async def find_slots(ctx: RunContext) -> str:
        """Open times."""
        await asyncio.sleep(secs)
        if fix: state["slots"] = True
        return "13:00"

    @session.llm_node
    async def node(ctx, chat_ctx, tools, model_settings):
        last = [i for i in chat_ctx.items if i.type in ("message", "function_call_output") and getattr(i, "role", "") not in ("system", "developer")][-1]
        log.append(last.type)
        if last.type == "function_call_output":
            state["slots"] = True
            yield "I have one o'clock."
        elif "bill" in (last.text_content or ""):
            if what == "handoff": yield "Sure, I'm putting you through to our billing team now, please stay on the line. "
            yield llm.ChatChunk(id="1", delta=llm.ChoiceDelta(role="assistant", tool_calls=[
                llm.FunctionToolCall(name="to_billing" if what == "handoff" else "find_slots", arguments="{}", call_id="c1")]))
        else:
            yield "You're welcome."

    @session.tts_node
    async def voice(ctx, text, model_settings):
        async for t in text:
            for _ in range(round(len(t.split()) * WORD / 0.02)):
                yield rtc.AudioFrame((np.zeros(RATE // 50) + 500).astype(np.int16).tobytes(), RATE, 1, RATE // 50)

    session.output.audio = Speaker()
    session.on("error", lambda e: log.append(f"error {e.error}"))
    await session.start(desk)
    session.generate_reply(user_input="A question about my bill.")
    if after is not None:
        await asyncio.sleep(after)
        try: await session.interrupt()
        except RuntimeError as e: log.append(str(e))  # refused: the tool disallowed it
        session.generate_reply(user_input="Okay, thanks.")
    await asyncio.sleep(9)
    out = [str(i.output)[:100] for i in session.history.items if i.type == "function_call_output"]
    await session.aclose()
    return dict(what=what, tool_s=secs, speaks=after, fix=fix, good=bool(state.get("billing" if what == "handoff" else "slots")), output=out, log=log)


async def main():
    jobs = [(w, a, s, f) for w in ("handoff", "state") for f in (False, True) for s in (0.2, 1.0, 3.0) for a in ((None, 0.5, 1.5, 6.0) if w == "handoff" else (None, 0.1, 0.8, 2.0))]
    out = await asyncio.gather(*(one(*j) for j in jobs))
    json.dump(out, open("v2_beta.json", "w"), indent=1)
    for o in out: print(o["what"], "fix" if o["fix"] else "plain", f"tool {o['tool_s']} s, speaks {o['speaks']}:", "ok" if o["good"] else "LOST", o["output"], o["log"])

async def try1():
    logging.basicConfig(level=logging.DEBUG)
    print(await one("handoff", None, 0.2))

if __name__ == "__main__":
    import sys
    if "try" not in sys.argv: logging.getLogger("livekit").setLevel(logging.CRITICAL)
    asyncio.run(try1() if "try" in sys.argv else main())
