"""The example agent in a real session: a scripted model calls the tool, two scripted recognisers agree, and the model never sees the number."""
import asyncio, os
from livekit.agents import AgentSession, llm
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from prometheus_client import REGISTRY
from tests.test_livekit import Ear, Silence
from tests.test_livekit_second import NUMBER, Whole

class Model(llm.LLM):
    """Says or calls what the script holds, one item a turn, and keeps everything it was shown."""
    def __init__(self, *script): super().__init__(); self.script, self.shown = list(script), []
    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k):
        self.shown.append(str(chat_ctx.to_dict())); return _Model(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)
class _Model(llm.LLMStream):
    async def _run(self):
        x = self._llm.script.pop(0); call = [llm.FunctionToolCall(name=x[1:], arguments="{}", call_id="c" + x)] if x[0] == "!" else []
        self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", content=None if call else x, tool_calls=call)))

def run(answers, second, model, kind):
    from example.agent import Intake
    async def main():
        ear, lines, said = Ear(), asyncio.Queue(), []; s = AgentSession(userdata={}, stt=ear, llm=model, turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.1, "max_delay": 0.3}})
        @s.on("conversation_item_added")
        def _(e):
            if e.item.type == "message" and e.item.role == "assistant": said.append(e.item.text_content); lines.put_nowait(1)
        s.input.audio = Silence(); await s.start(Intake(second=second))
        for a in answers: await asyncio.wait_for(lines.get(), 8); await asyncio.sleep(0.4); ear.hears(a)
        await asyncio.wait_for(lines.get(), 15); await s.aclose(); return s.userdata, said
    return asyncio.run(main())
count = lambda kind, status: REGISTRY.get_sample_value("sayback_values_total", dict(kind=kind, status=status, second="heard")) or 0

def test_number_is_saved_without_the_model_seeing_it():
    before = count("digits", "agreed"); m = Model("Hello, how can I help?", "!take_number", "Thanks, someone will call you back."); data, said = run(["please call me back", NUMBER], Whole("415-023-1234"), m, "digits")
    assert data == {"digits": "4150231234"} and said[-1].startswith("Thanks"), (data, said); assert count("digits", "agreed") == before + 1
    assert not any("4150231234" in x or "one five" in x for x in m.shown), m.shown[-1]
def test_a_wrong_read_back_stays_out_of_the_models_history():
    m = Model("Hello, how can I help?", "!take_name", "Thanks."); data, said = run(["take a message", "T A B", "No, it's P as in Peter", "yes"], Whole("T A B"), m, "name")
    assert data == {"name": "PAB"} and "I have T, A, B" in said[2]; assert "T, A, B" not in m.shown[-1] and "how can I help" in m.shown[-1]
def test_unsettled_name_goes_to_a_person():
    m = Model("Hello, how can I help?", "!take_name", "A person will call you."); data, said = run(["take a message", "Q X Z", "no", "Q X Z", "no"], Whole(*["Q X"] * 6), m, "name")
    assert data == {} and "Not settled" in m.shown[-1], said
def test_models_named_in_the_example_exist(monkeypatch):
    import typing, example.agent as E; from livekit.agents import inference; from livekit.agents.inference import stt
    for k in ("LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"): monkeypatch.setenv(k, "test")
    assert E.MAIN in typing.get_args(stt.DeepgramModels) and E.SECOND in typing.get_args(stt.AssemblyAIModels); assert E.Intake()._second.capabilities.streaming
