import asyncio, json, logging, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from livekit.agents import Agent, AgentSession
from fakes import RecordingLLM, ScriptedSTT, Silence
from touches import TouchAgent, TouchLog, written
logging.getLogger("livekit").setLevel(logging.CRITICAL)

def pkt(seq, text, t=None, id=None): return json.dumps({"id": id or f"a{seq}", "seq": seq, "t": seq if t is None else t, "text": text}).encode()

class Naive(TouchAgent):
    """What you'd write first: put the touches into the message when the turn ends."""
    async def on_user_turn_completed(self, turn_ctx, new_message): new_message.content.append(f"[{written([t.text for t in self.touches.take()])}]")
    async def llm_node(self, chat_ctx, tools, ms):
        async for c in Agent.default.llm_node(self, chat_ctx, tools, ms): yield c

class OnlyLLMNode(TouchAgent):
    """The other first idea: read the touches when the model is called, and nothing else."""
    async def on_user_turn_completed(self, turn_ctx, new_message): new_message.extra["touches"] = [t.text for t in self.touches.take()]

async def call(cls, script, touches, secs=3.0, **attrs):
    model = RecordingLLM(); s = AgentSession(stt=ScriptedSTT(script), llm=model, turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.4, "max_delay": 0.6}})
    agent = cls(instructions=""); [setattr(agent, k, v) for k, v in attrs.items()]; s.input.audio = Silence(); said = []
    s.on("conversation_item_added", lambda e: said.append((time.time(), e.item.role, e.item.text_content)))
    await s.start(agent); t0 = time.time()
    async def feed():
        for at, data in sorted(touches, key=lambda x: x[0]): await asyncio.sleep(max(0, t0 + at - time.time())); agent.touches.receive(data)
    f = asyncio.create_task(feed()); await asyncio.sleep(secs); await f; hist = s.history.items; await s.aclose()
    reply = [(t - t0, x) for t, r, x in said if r == "assistant"]
    return {"asked": [(round(t - t0, 2), x) for t, x in model.asked], "reply": reply, "used": model.asked[int(reply[0][1].split()[1]) - 1][1] if reply else None, "said": [x for _, r, x in said if r == "user"], "history": hist}

ONE = [(0.2, "start", ""), (0.5, "interim", "he goes"), (0.95, "preflight", "he goes there"), (1.2, "final", "he goes there"), (1.25, "end", "")]
def run(*a, **k): return asyncio.run(call(*a, **k))

def test_touches_reach_the_model_and_the_transcript_stays_clean():
    r = run(TouchAgent, ONE, [(0.1, pkt(1, "O5")), (0.8, pkt(2, "(25,8)"))])
    assert r["used"] == "he goes there\n[touches in order: #1 O5; #2 (25,8)]" and r["said"] == ["he goes there"]

def test_early_reply_is_kept_when_nothing_changed():
    r = run(TouchAgent, ONE, [(0.1, pkt(1, "O5")), (0.8, pkt(2, "(25,8)"))]); assert len(r["asked"]) == 1, r["asked"]

def test_naive_way_throws_the_early_reply_away():
    r = run(Naive, ONE, [(0.1, pkt(1, "O5")), (0.8, pkt(2, "(25,8)"))]); assert len(r["asked"]) == 2, r["asked"]

def test_a_touch_after_the_early_reply_began_is_not_lost():
    late = [(0.1, pkt(1, "O5")), (1.3, pkt(2, "(25,8)"))]
    assert "#2" in run(TouchAgent, ONE, late)["used"]
    assert "#2" not in run(OnlyLLMNode, ONE, late)["used"]  # the quiet bug

def test_a_touch_after_the_turn_ended_makes_it_answer_again():
    r = run(TouchAgent, ONE, [(0.1, pkt(1, "O5")), (1.85, pkt(2, "(25,8)"))], secs=3.6)
    assert r["asked"][-1][1].endswith("#1 O5; #2 (25,8)]"), r["asked"]; assert r["said"] == ["he goes there"]
    assert [m.extra["touches"] for m in r["history"] if getattr(m, "role", "") == "user"] == [["O5", "(25,8)"]]

def test_no_waiting_and_no_second_answer_when_nothing_is_owed():
    r = run(TouchAgent, ONE, [(0.1, pkt(1, "O5")), (0.8, pkt(2, "(25,8)")), (1.85, pkt(3, "O2"))], secs=3.6)
    assert len(r["reply"]) == 1 and len(r["asked"]) == 1

def test_a_touch_long_after_belongs_to_the_next_turn():
    r = run(TouchAgent, ONE, [(0.1, pkt(1, "O5")), (3.6, pkt(2, "(25,8)"))], secs=4.2); assert len(r["asked"]) == 1

def test_the_optional_wait_still_works():
    r = run(TouchAgent, ONE, [(0.1, pkt(1, "O5")), (1.85, pkt(2, "(25,8)"))], late_wait=0.6); assert "#2" in r["used"] and len(r["reply"]) == 1

def test_repeats_and_wrong_order():
    r = run(TouchAgent, ONE, [(0.3, pkt(2, "(25,8)")), (0.4, pkt(1, "O5")), (0.5, pkt(1, "O5")), (0.6, b"{bad"), (0.6, b"[]"), (0.6, b"null")]); assert r["used"].endswith("#1 O5; #2 (25,8)]")

def test_next_turn_starts_empty_and_history_keeps_the_first():
    two = ONE + [(2.6, "start", ""), (3.0, "final", "and he shoots"), (3.05, "end", "")]
    r = run(TouchAgent, two, [(0.1, pkt(1, "O5")), (0.8, pkt(2, "(25,8)")), (2.5, pkt(3, "O2"))], secs=4.8)
    assert r["asked"][-1][1] == "and he shoots\n[touches in order: #1 O2]"; assert [m.extra.get("touches") for m in r["history"] if getattr(m, "role", "") == "user"] == [["O5", "(25,8)"], ["O2"]]

def test_log_drops_old_and_bad():
    async def go():
        log = TouchLog(max_age=0.05); assert log.receive(pkt(1, "x")); assert not log.receive(pkt(1, "x")); assert not log.receive(pkt(2, "x"), "chat"); assert not log.receive(b'{"id":1,"seq":1e999,"t":1}'); await asyncio.sleep(0.08); assert log.take() == []
    asyncio.run(go())

# --- found by the outside review on Dec 25: each failed before the fix ---
from types import SimpleNamespace
from livekit.agents import function_tool, llm
from fakes import _Reply
OWED = [(0.2, "start", ""), (1.2, "final", "he goes there"), (1.25, "end", "")]

def test_a_touch_just_before_the_next_sentence_belongs_to_it():
    two = OWED + [(2.5, "start", ""), (2.9, "final", "he shoots"), (2.95, "end", "")]
    r = run(TouchAgent, two, [(0.1, pkt(1, "O5")), (2.2, pkt(2, "O2"))], secs=4.6)
    assert [x for _, x in r["asked"]] == ["he goes there\n[touches in order: #1 O5]", "he shoots\n[touches in order: #1 O2]"], r["asked"]

class _ToolReply(_Reply):
    async def _run(self):
        await asyncio.sleep(0.1); done = any(i.type == "function_call_output" for i in self._chat_ctx.items[-2:])
        self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", content="saved 1") if done else llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name="save_play", arguments="{}", call_id=f"c{self.n}")])))

def test_a_late_touch_never_runs_a_tool_twice(monkeypatch):
    import fakes; monkeypatch.setattr(fakes, "_Reply", _ToolReply); ran = []
    class Saver(TouchAgent):
        @function_tool
        async def save_play(self) -> str:
            """Save the play."""
            ran.append(1); return "saved"
    r = run(Saver, OWED, [(0.1, pkt(1, "O5")), (2.1, pkt(2, "(25,8)"))], secs=4.0)
    assert len(ran) == 1; assert [m.extra["touches"] for m in r["history"] if getattr(m, "role", "") == "user"] == [["O5", "(25,8)"]]

def test_typed_messages_use_each_touch_once():
    async def go():
        model = RecordingLLM(0.05); s = AgentSession(llm=model); a = TouchAgent(instructions=""); await s.start(a)
        a.touches.receive(pkt(1, "O5")); a.touches.receive(pkt(2, "(25,8)")); await a.text_input(s, SimpleNamespace(text="he goes there")); await asyncio.sleep(0.6); await a.text_input(s, SimpleNamespace(text="thanks")); await asyncio.sleep(0.6); await s.aclose(); return [x for _, x in model.asked]
    assert asyncio.run(go()) == ["he goes there\n[touches in order: #1 O5; #2 (25,8)]", "thanks"]

def test_a_handoff_keeps_the_touches_when_the_log_is_shared():
    async def go():
        model = RecordingLLM(0.1); s = AgentSession(stt=ScriptedSTT(OWED), llm=model, turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.3, "max_delay": 0.4}})
        a = TouchAgent(instructions=""); s.input.audio = Silence(); await s.start(a); a.touches.receive(pkt(1, "O5")); a.touches.receive(pkt(2, "(25,8)"))
        await asyncio.sleep(2.2); b = TouchAgent(instructions="", touches=a.touches, chat_ctx=a.chat_ctx.copy()); s.update_agent(b); await asyncio.sleep(0.2)
        a.touches.receive(pkt(3, "O2"))  # the room keeps feeding the one log
        msg = llm.ChatMessage(role="user", content=["he shoots"]); await b.on_user_turn_completed(llm.ChatContext.empty(), msg); owner = b.touches.on_touch == b._touched
        seen = [c async for c in b.llm_node(llm.ChatContext(items=[*b.chat_ctx.items, msg]), [], None)]; items = model.last_ctx.items; await s.aclose()
        return msg.extra["touches"], owner, bool(seen), [i.content[-1] for i in items if i.type == "message" and i.role == "user"]
    got = asyncio.run(go()); assert got == (["O2"], True, True, ["[touches in order: #1 O5; #2 (25,8)]", "[touches in order: #1 O2]"]), got

def test_a_harmless_tool_is_run_again_with_the_late_touch(monkeypatch):
    import fakes; monkeypatch.setattr(fakes, "_Reply", _ToolReply); ran, ctxs = [], []
    chat = RecordingLLM.chat; monkeypatch.setattr(RecordingLLM, "chat", lambda self, **k: (ctxs.append(k["chat_ctx"]), chat(self, **k))[1])
    class Drawer(TouchAgent):
        redo_tools = True
        @function_tool
        async def save_play(self) -> str:
            """Draw the play."""
            ran.append(1); return "Drawn."
    r = run(Drawer, OWED, [(0.1, pkt(1, "O5")), (2.0, pkt(2, "(25,8)"))], secs=4.2)
    assert len(ran) == 2 and "#2 (25,8)" in r["asked"][-1][1]
    assert not any(i.id == "lk.unheard_results_note" for c in ctxs for i in c.items)  # LiveKit's "don't make them again"
    assert any("call the tool again" in (i.text_content or "") for c in ctxs for i in c.items if i.type == "message")
