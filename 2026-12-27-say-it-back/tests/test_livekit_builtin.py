"""What LiveKit 1.9.7's own GetPhoneNumberTask guarantees in code (scripted model, so nothing here is about how a real model talks)."""
import asyncio, json, pytest
from livekit.agents import Agent, AgentSession, llm
from livekit.agents.beta.workflows import GetPhoneNumberTask
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS

class Script(llm.LLM):
    """Plays a list of replies: a string is spoken, (tool, args) is a tool call. Keeps what tools answered."""
    def __init__(self, turns): super().__init__(); self.turns, self.tool_out = list(turns), []
    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k):
        self.tool_out = [i.output for i in chat_ctx.items if i.type == "function_call_output"]
        return _R(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)
class _R(llm.LLMStream):
    async def _run(self):
        t = self._llm.turns.pop(0) if self._llm.turns else "."
        d = llm.ChoiceDelta(role="assistant", content=t) if isinstance(t, str) else llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name=t[0], arguments=json.dumps(t[1]), call_id=f"c{len(self._llm.turns)}")])
        self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=d))

def play(turns, users, **kw):
    async def main():
        m = Script(turns); out = asyncio.get_running_loop().create_future()
        class Host(Agent):
            async def on_enter(self): out.set_result(await GetPhoneNumberTask(**kw))
        async with AgentSession(llm=m) as s:
            await s.start(Host(instructions="")); await asyncio.sleep(0.6)
            for u in users: s.generate_reply(user_input=u); await asyncio.sleep(0.8)
            return (out.result().phone_number if out.done() else None), m.tool_out
    return asyncio.run(asyncio.wait_for(main(), 15))

def test_a_ten_digit_number_missing_one_digit_is_accepted_as_valid():
    got, _ = play(["Your number?", ("update_phone_number", {"phone_number": "415023123"})], ["four one five oh two three one two three"], require_confirmation=False)
    assert got == "415023123"
def test_six_digits_are_refused():
    got, out = play(["Your number?", ("update_phone_number", {"phone_number": "415023"}), "Again?"], ["four one five oh two three"], require_confirmation=False)
    assert got is None and "Invalid" in out[-1]
@pytest.mark.skipif(__import__("livekit.agents", fromlist=["x"]).__version__ == "1.8.0", reason="1.8.0 did not give the exact digits yet; 1.8.6 does")
def test_digit_by_digit_wording_comes_only_with_the_second_value():
    _, out = play(["Your number?", ("update_phone_number", {"phone_number": "4150231234"}), "415 023 1234?", ("update_phone_number", {"phone_number": "4150231235"}), "ok?"],
                  ["4150231234", "no, it ends in five"], require_confirmation=True)
    assert "in groups" in out[0] and "4 1 5" not in out[0]; assert "4 1 5 0 2 3 1 2 3 5" in out[1]
