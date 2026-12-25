import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from livekit.agents import Agent, AgentSession, llm
from fakes import Silence
from test_touches import pkt
from touches import RealtimeTouchAgent, TouchAgent, TouchLog, touch_tool

class FakeRealtime(llm.RealtimeModel):
    """Finds the turns itself, like GPT-Live or Gemini Live, and keeps what it was sent."""
    def __init__(self):
        super().__init__(capabilities=llm.RealtimeCapabilities(message_truncation=False, turn_detection=True, user_transcription=True, auto_tool_reply_generation=False, audio_output=False, manual_function_calls=False, mutable_chat_context=True, mutable_instructions=True, mutable_tools=True)); self.log = []
    def session(self, **k): self.s = FakeSession(self); return self.s
    async def aclose(self): pass

class FakeSession(llm.RealtimeSession):
    def __init__(self, m): super().__init__(m); self.m, self._ctx = m, llm.ChatContext.empty()
    chat_ctx = property(lambda s: s._ctx); tools = property(lambda s: llm.ToolContext.empty())
    async def update_instructions(self, instructions): pass
    async def update_chat_ctx(self, chat_ctx, **k):
        old = {i.id for i in self._ctx.items}; self.m.log += [("text", i.text_content) for i in chat_ctx.items if i.id not in old and i.type == "message" and i.role == "user"]; self._ctx = chat_ctx.copy()
    async def update_tools(self, tools): pass
    def update_options(self, **k): pass
    def push_audio(self, frame): self.m.log.append(("audio", None))
    def push_video(self, frame): pass
    def generate_reply(self, **k): return asyncio.get_running_loop().create_future()
    def commit_audio(self): pass
    def clear_audio(self): pass
    def interrupt(self): pass
    def truncate(self, **k): pass
    async def aclose(self): pass

async def call(cls):
    m = FakeRealtime(); s = AgentSession(llm=m); a = cls(instructions=""); s.input.audio = Silence(); hook = []
    if cls is TouchAgent:
        async def seen(*x): hook.append(1)
        a.on_user_turn_completed = seen
    await s.start(a); await asyncio.sleep(0.3); a.touches.receive(pkt(1, "O5")); await asyncio.sleep(0.4)
    m.s.emit("input_speech_started", llm.InputSpeechStartedEvent()); a.touches.receive(pkt(3, "(9,9)")); a.touches.receive(pkt(2, "(25,8)")); await asyncio.sleep(0.2)
    m.s.emit("input_speech_stopped", llm.InputSpeechStoppedEvent(user_transcription_enabled=True)); m.s.emit("input_audio_transcription_completed", llm.InputTranscriptionCompleted(item_id="u1", transcript="he goes there", is_final=True)); await asyncio.sleep(0.4); await s.aclose()
    return m.log, hook

def test_each_touch_reaches_the_model_between_audio_frames():
    log, _ = asyncio.run(call(RealtimeTouchAgent)); texts = [t for k, t in log if k == "text"]
    assert texts == ["[touched while speaking: #1 O5]", "[touched while speaking: #2 (25,8); #3 (9,9)]"], texts
    i = [n for n, x in enumerate(log) if x[0] == "text"]; assert "audio" in [k for k, _ in log[i[0]:i[1]]]

def test_the_ordinary_adapter_is_never_called_here():
    log, hook = asyncio.run(call(TouchAgent)); assert hook == [] and [k for k, _ in log if k == "text"] == []

def test_models_that_would_drop_touches_are_refused():
    import pytest
    ok = FakeRealtime(); RealtimeTouchAgent.check(ok); ok._capabilities.mutable_chat_context = False
    for m in (ok, object()):
        with pytest.raises(ValueError): RealtimeTouchAgent.check(m)

def test_the_tool_hands_over_each_touch_once_and_waits_briefly():
    async def go():
        log = TouchLog(); tool = touch_tool(log, wait=0.2); log.receive(pkt(2, "(25,8)")); log.receive(pkt(1, "O5"))
        assert await tool() == "touches in order: #1 O5; #2 (25,8)" and await tool() == "touches in order: none"
        asyncio.get_running_loop().call_later(0.05, log.receive, pkt(3, "O2")); assert await tool() == "touches in order: #1 O2"
    asyncio.run(go())

def test_a_model_that_only_has_tools_gets_the_touches_through_a_real_session():
    async def go():
        m = FakeRealtime(); m._capabilities.mutable_chat_context = False; log = TouchLog(); s = AgentSession(llm=m); s.input.audio = Silence(); out = []
        s.on("function_tools_executed", lambda e: out.extend(o.output for o in e.function_call_outputs))
        await s.start(Agent(instructions="", tools=[touch_tool(log)])); log.receive(pkt(1, "O5")); log.receive(pkt(2, "(25,8)"))
        async def msgs():
            return; yield
        async def calls(): yield llm.FunctionCall(call_id="c1", name="what_the_user_touched", arguments="{}")
        m.s.emit("generation_created", llm.GenerationCreatedEvent(message_stream=msgs(), function_stream=calls(), user_initiated=False)); await asyncio.sleep(1.0); await s.aclose()
        assert out == ["touches in order: #1 O5; #2 (25,8)"], out
    asyncio.run(go())

def test_a_refused_model_is_reported_even_with_its_own_on_enter(caplog):
    class Greeter(RealtimeTouchAgent):
        async def on_enter(self): pass
    async def go(on_agent):
        m = FakeRealtime(); m._capabilities.mutable_chat_context = False
        s = AgentSession(**({} if on_agent else {"llm": m})); a = Greeter(instructions="", **({"llm": m} if on_agent else {})); s.input.audio = Silence(); await s.start(a); a.touches.receive(pkt(1, "O5")); await asyncio.sleep(0.2); left = len(a.touches.peek()); await s.aclose(); return left, [t for k, t in m.log if k == "text"]
    for on_agent in (False, True):
        caplog.clear(); assert asyncio.run(go(on_agent)) == (1, []); assert "NOT reaching" in caplog.text

def test_a_good_model_on_the_agent_itself_is_accepted():
    async def go():
        m = FakeRealtime(); s = AgentSession(); a = RealtimeTouchAgent(instructions="", llm=m); s.input.audio = Silence(); await s.start(a); a.touches.receive(pkt(1, "O5")); await asyncio.sleep(0.3); await s.aclose(); return [t for k, t in m.log if k == "text"]
    assert asyncio.run(go()) == ["[touched while speaking: #1 O5]"]
