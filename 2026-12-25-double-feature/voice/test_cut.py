"""python -m pytest voice/test_cut.py   A fake model API on this machine; nothing goes out."""
import asyncio, json, os, pytest, sys
sys.path.insert(0, os.path.dirname(__file__)); os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
pytest.importorskip("livekit.plugins.openai")
import cut_off as C
from cut_guard import CutGuard, unfinished
from livekit.agents import Agent, function_tool, llm
SORRY, THERE = CutGuard().cut_line("user"), CutGuard().cut_line("tool")
def case(i, A): return asyncio.run(C.run(*C.CASES[i], A))
def test_unfinished():
    for bad in ('{"a":1', '{"a":"x', '{"a":["x"', '{"a":"x\\"', "{"): assert unfinished(bad), bad
    for ok in ('{"a":1}', "{}", "", '{"a":"}"}', '{"a":"say \\"hi\\" {["}', '{"a":1,}', "book four"): assert not unfinished(ok), ok
# What LiveKit does today. If one of these fails after an upgrade, the guard may no longer be needed.
@pytest.mark.parametrize("i", [1, 4, 5])
def test_today_a_cut_call_is_silence(i): assert case(i, Agent) == ([], [], 1, [])
@pytest.mark.parametrize("i", [2, 3])
def test_today_a_mislabelled_cut_runs_the_tool_on_half_a_number(i): assert case(i, Agent)[0] == [(1, "today")]
@pytest.mark.parametrize("i", range(1, 6))
def test_guard_never_runs_it_and_never_goes_quiet(i): calls, said, _, err = case(i, C.Guarded); assert calls == [] and said == [SORRY] and not err
def test_guard_finishes_a_lost_promise(): assert case(6, C.Guarded)[1] == ["Let me book that. " + SORRY]
def test_guard_second_try_works(): assert case(7, C.Guarded)[:2] == ([(12, "Friday")], ["Booked."])
@pytest.mark.parametrize("i", [0, 8])
def test_guard_leaves_whole_replies_alone(i): assert case(i, C.Guarded) == case(i, Agent)

# The guard on made-up streams: what the model node yields, reply by reply.
def call(*calls): return llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name=n, arguments=a, call_id=n) for n, a in calls]))
def text(t): return llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", content=t))
def used(n): return llm.ChatChunk(id="x", usage=llm.CompletionUsage(completion_tokens=n, prompt_tokens=1, total_tokens=n + 1))
@function_tool
async def book(people: int): "Book."
@function_tool
async def cancel(day: str = "today"): "Cancel."
@function_tool
async def hang_up(): "End."
raw = function_tool(lambda raw_arguments: None, raw_schema={"name": "rawbook", "description": "", "parameters": {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}})
def play(*replies, last="user", **k):
    n = 0
    class Base:
        async def llm_node(self, *a):
            nonlocal n
            n += 1
            for c in replies[n - 1]: yield c
    class A(CutGuard, Base): pass
    for x, v in k.items(): setattr(A, x, v)
    ctx = llm.ChatContext.empty()
    if last == "user": ctx.add_message(role="user", content="hi")
    if last == "tool": ctx.items.append(llm.FunctionCallOutput(call_id="c", name="lookup", output="3 tables", is_error=False))
    async def go(): return [c async for c in A().llm_node(ctx, [book, cancel, hang_up, raw], None)]
    out = asyncio.run(go()); ran = [(t.name, t.arguments) for c in out if not isinstance(c, str) and c.delta for t in c.delta.tool_calls]
    return ran, "".join(c if isinstance(c, str) else (c.delta and c.delta.content) or "" for c in out), n
GOOD = [("cancel", '{"day":"Mon"}'), ("book", '{"people":12}')]
def test_two_calls_one_cut_runs_neither_then_both_once():
    assert play([call(GOOD[0]), call(("book", '{"people":1'))], [call(*GOOD)]) == (GOOD, "", 2)
    assert play([call(GOOD[0]), used(8)], cut_max_tokens=8) == ([], SORRY, 1)      # the limit swallowed a second call, perhaps
def test_cut_right_after_the_name():
    assert play([call(("book", ""))], [call(GOOD[1])]) == ([GOOD[1]], "", 2) and play([call(("cancel", ""))]) == ([("cancel", "")], "", 1)      # cancel's only argument is optional
    assert play([call(("rawbook", ""))], [call(("rawbook", '{"n":1}'))])[0] == [("rawbook", '{"n":1}')]
    assert play([call(("hang_up", ""))]) == ([("hang_up", "")], "", 1)
def test_silence():
    assert play([], [text("Three tables.")], last="tool") == ([], "Three tables.", 2) and play([], [], last="tool") == ([], THERE, 2)
    assert play([], [], last="start") == ([], "", 2) and play([], []) == ([], SORRY, 2) and play([], cut_allow_silence=True) == ([], "", 1)
def test_the_limit():
    assert play([text("Let me book that."), used(8)], cut_max_tokens=8) == ([], "Let me book that. " + SORRY, 1)
    assert play([text("Let me book that."), used(8)]) == ([], "Let me book that.", 1)      # not told the limit: nothing to notice, as the docstring says
    assert play([text("Hello."), used(7)], cut_max_tokens=8) == ([], "Hello.", 1)
def test_words_and_a_call_in_one_chunk_and_nothing_changed_in_place():
    c = llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", content="One moment.", tool_calls=[llm.FunctionToolCall(name="book", arguments='{"people":2}', call_id="b")]))
    was = c.model_dump_json(); assert play([c]) == ([("book", '{"people":2}')], "One moment.", 1) and c.model_dump_json() == was
def test_the_base_class_node_still_runs():
    class Loud(Agent):
        async def llm_node(self, *a): return "from the base"
    class A(CutGuard, Loud): pass
    async def go(): return [c async for c in A(instructions="x").llm_node(llm.ChatContext.empty(), [], None)]
    assert asyncio.run(go()) == ["from the base"]

# OpenAI's Responses API over HTTP, cut by max_output_tokens
def responses(A, words=""):
    from aiohttp import web; from livekit.agents import AgentSession; from livekit.plugins import openai
    async def go():
        ran, errs = [], []
        async def api(q):
            r = web.StreamResponse(headers={"content-type": "text/event-stream"}); await r.prepare(q); n = 0
            base = {"id": "r1", "object": "response", "created_at": 1, "model": "m", "output": [], "parallel_tool_calls": True, "tool_choice": "auto", "tools": [], "status": "in_progress"}
            async def send(t, **k):
                nonlocal n
                n += 1; await r.write(f"event: {t}\ndata: {json.dumps({'type': t, 'sequence_number': n, **k})}\n\n".encode())
            await send("response.created", response=base)
            if words: await send("response.output_text.delta", item_id="m1", output_index=0, content_index=0, delta=words, logprobs=[])
            item = {"type": "function_call", "id": "f1", "call_id": "c1", "name": "seat", "arguments": '{"people":1', "status": "incomplete"}
            await send("response.output_item.done", output_index=0, item=item); await send("response.incomplete", response={**base, "status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}, "output": [item]}); return r
        app = web.Application(); app.router.add_post("/v1/responses", api); R = web.AppRunner(app); await R.setup(); S = web.TCPSite(R, "127.0.0.1", 0); await S.start(); port = S._server.sockets[0].getsockname()[1]
        @function_tool
        async def seat(people: int): "Seat."; ran.append(people)
        said = None
        try:
            async with AgentSession(llm=openai.responses.LLM(model="m", api_key="none", base_url=f"http://127.0.0.1:{port}/v1", use_websocket=False)) as s:
                s.on("error", lambda e: errs.append(str(e.error)[:200])); await s.start(A(instructions="x", tools=[seat])); res = await asyncio.wait_for(s.run(user_input="twelve"), 12); said = [e.item.text_content for e in res.events if e.type == "message" and e.item.role == "assistant"]
        except Exception as e: errs.append(repr(e)[:200])
        await R.cleanup(); return ran, said, errs
    return asyncio.run(go())
def test_responses_api_today(): ran, said, errs = responses(Agent); assert ran == [] and not said and errs, (ran, said, errs)
def test_responses_api_guarded(): ran, said, _ = responses(C.Guarded); assert ran == [] and said == [SORRY], (ran, said, _)
def test_responses_api_guarded_after_words(): ran, said, _ = responses(C.Guarded, "Let me book that."); assert ran == [] and said == ["Let me book that. " + SORRY], (ran, said, _)

def test_the_limit_is_read_from_the_llm():
    from livekit.agents import inference; from livekit.plugins import openai; from cut_guard import limit_of
    k = dict(model="m", api_key="x"); assert limit_of(openai.LLM(**k, max_completion_tokens=300)) == 300 and limit_of(openai.LLM(**k)) is None and limit_of(None) is None
    assert limit_of(openai.responses.LLM(**k, max_output_tokens=200, use_websocket=False)) == 200
    assert limit_of(inference.LLM("openai/gpt-4.1-mini", api_key="a", api_secret="b", extra_kwargs={"max_completion_tokens": 150})) == 150
    f = llm.FallbackAdapter([openai.LLM(**k, max_completion_tokens=300), openai.LLM(**k, max_completion_tokens=250)]); assert limit_of(f) == 300
    f._active_instance = f._llm_instances[1]; assert limit_of(f) == 250

# The Anthropic and Google plugins (cut_off_more.py). Skipped where they aren't installed.
@pytest.fixture(scope="module")
def more():
    pytest.importorskip("livekit.plugins.anthropic"); pytest.importorskip("livekit.plugins.google"); import cut_off_more as M
    todo = [(k, n) for k, c in (("anthropic", M.A_CASES), ("google", M.G_CASES)) for n in c]
    async def go(A): return dict(zip(todo, await asyncio.gather(*(M.run(*t, A) for t in todo))))
    return asyncio.run(go(Agent)), asyncio.run(go(M.Guarded))
LOST = [("anthropic", "cut call"), ("anthropic", "cut once, then whole"), ("anthropic", "line drops in the call"), ("google", "limit, nothing arrived"), ("google", "call could not be read")]
def test_other_plugins_today_the_caller_hears_nothing(more):
    for c in LOST: assert more[0][c][:2] == ([], []), c
    assert more[0]["anthropic", "a whole call, then a cut one"][0] == [("cancel", "Monday")]      # half of what was asked
def test_other_plugins_guarded(more):
    for c in LOST + [("anthropic", "a whole call, then a cut one")]: assert more[1][c][:2] == ([], [SORRY]), c
    assert more[1]["anthropic", "words, then a cut call"][:2] == ([], ["Let me book that. " + SORRY]) and more[1]["anthropic", "words cut by the limit"][1][0].endswith(SORRY)      # Anthropic's own 1024
    for k in ("anthropic", "google"): assert more[1][k, "whole call"][:4] == more[0][k, "whole call"][:4] == ([("book", 12, "Friday")], ["Done."], 2, [])
def test_not_noticed_with_these_plugins(more):      # known gaps, as the README says
    for c in (("anthropic", "words, line drops in the call"), ("google", "words, then it could not be read"), ("google", "words, then the limit")): assert more[1][c][1] == ["Let me book that."], c
def test_other_failures_are_still_raised():
    from livekit.agents import APIConnectionError, APIStatusError; from cut_guard import cut_error
    assert not cut_error(APIStatusError("overloaded", status_code=529)) and not cut_error(APIConnectionError("failed to generate LLM completion after 4 attempts"))
    class Base:
        async def llm_node(self, *a):
            raise APIStatusError("overloaded", status_code=529); yield
    class A(CutGuard, Base): pass
    async def go(): return [c async for c in A().llm_node(llm.ChatContext.empty(), [], None)]
    with pytest.raises(APIStatusError): asyncio.run(go())
def test_livekit_hangs_up_on_the_fourth_cut_reply_and_not_with_the_guard():
    pytest.importorskip("livekit.plugins.anthropic"); import cut_off_more as M
    assert asyncio.run(M.hangs_up(Agent)) == 4 and asyncio.run(M.hangs_up(M.Guarded)) is None      # LiveKit counts errors until the agent speaks
@pytest.mark.parametrize("i", range(1, 7))
def test_livekit_inference_behaves_the_same(i):
    both = [asyncio.run(C.run(*C.CASES[i], A, C.gateway)) for A in (Agent, C.Guarded)]; assert both == [case(i, Agent), case(i, C.Guarded)]

# From an outside review
def test_what_a_reply_answers():
    from cut_guard import answering
    c = llm.ChatContext.empty(); hi = c.add_message(role="assistant", content="Hello."); assert answering(c.items, {hi.id}) == "start"
    c.add_message(role="user", content="A table?"); c.add_message(role="assistant", content="Kitchen closes at 10."); c.add_message(role="system", content="Be brief.")
    assert answering(c.items, {hi.id}) == "user"      # looked-up facts and instructions put in after the caller spoke
    said = c.add_message(role="assistant", content="Yes, at 7."); c.add_message(role="system", content="Check in."); assert answering(c.items, {hi.id, said.id}) == "start"
class Fake(llm.LLM):
    """A model that yields chunks or raises."""
    def __init__(self, *out, limit=None): super().__init__(); self.out = out; self._opts = {"extra_kwargs": {"max_completion_tokens": limit}} if limit else None
    def chat(self, *, chat_ctx, tools=None, conn_options=None, **k):
        from livekit.agents import APIConnectOptions
        out = self.out
        class S(llm.LLMStream):
            async def _run(self):
                for x in out:
                    if isinstance(x, Exception): raise x
                    self._event_ch.send_nowait(x)
        return S(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=APIConnectOptions(max_retry=0, timeout=5))
def spoken(*models, flag=False):
    from livekit.agents import AgentSession
    class A(C.Guarded): cut_allow_silence = flag
    async def go():
        said = []; f = llm.FallbackAdapter(list(models), max_retry_per_llm=0) if len(models) > 1 else models[0]
        async with AgentSession(llm=f) as s:
            s.on("conversation_item_added", lambda e: said.append(e.item.text_content) if e.item.type == "message" and e.item.role == "assistant" else None); await s.start(A(instructions="x"))
            try: await asyncio.wait_for(s.run(user_input="hi"), 12)
            except Exception: pass
        assert all(not m._events.get("error") or len(m._events["error"]) <= 1 for m in models); return said
    return asyncio.run(go())
def test_a_fallback_adapter():
    from livekit.agents import APIStatusError as E
    cut, down, empty = lambda: E("x was cut off (stop_reason=max_tokens)", retryable=False), lambda: E("overloaded", status_code=529, retryable=False), lambda: E("no response generated", body="finish reason: FinishReason.STOP", retryable=False)
    assert spoken(Fake(cut()), Fake(cut())) == [SORRY] and spoken(Fake(down()), Fake(down())) == [] and spoken(Fake(cut()), Fake(down())) == spoken(Fake(down()), Fake(cut())) == [SORRY]      # an outage alone is not ours to explain
    assert spoken(Fake(text("Three tables."), used(400), limit=1000), Fake(limit=250)) == ["Three tables."]      # the other model's limit doesn't count
    assert spoken(Fake(cut()), Fake(text("Three"), used(250), limit=250)) == ["Three " + SORRY]
    assert spoken(Fake(empty())) == [SORRY] and spoken(Fake(empty()), flag=True) == [] and spoken(Fake(cut()), flag=True) == [SORRY]
def test_gemini_4_has_no_usable_limit():
    google = pytest.importorskip("livekit.plugins.google"); from cut_guard import limit_of
    m = lambda n: google.LLM(model=n, api_key="x", max_output_tokens=100); assert limit_of(m("gemini-2.5-flash")) == 100 and limit_of(m("gemini-4-argon")) is None

# From a second review
def test_a_new_agent_whose_first_reply_is_empty():
    from livekit.agents import AgentSession
    @function_tool
    async def billing(): "Move to billing."; return New(instructions="billing")
    class New(C.Guarded):
        async def on_enter(self): self.session.generate_reply()
    class Turns(Fake):
        def chat(self, **k): self.out = self.turns.pop(0) if self.turns else (); return super().chat(**k)
    async def go(turns, ask):
        m = Turns(); m.turns = turns; said = []
        async with AgentSession(llm=m) as s:
            s.on("conversation_item_added", lambda e: said.append(e.item.text_content) if e.item.type == "message" and e.item.role == "assistant" else None)
            await s.start(C.Guarded(instructions="x", tools=[billing]) if ask else New(instructions="x"))
            if ask: s.generate_reply(user_input="billing please")
            await asyncio.sleep(.6)
        return said
    assert asyncio.run(go([[call(("billing", "{}"))]], True)) == [THERE]      # never "say that again": a tool has run
    assert asyncio.run(go([], False)) == []      # the very first greeting: the caller has said nothing yet
def test_two_replies_at_once_and_an_early_close():
    from livekit.agents import APIStatusError as E
    class Slow(Fake):
        n = 0
        def chat(self, **k): Slow.n += 1; self.out = (E("x was cut off (stop_reason=max_tokens)", retryable=False),) if k["chat_ctx"].items[-1].text_content == "cut" else (E("overloaded", status_code=529, retryable=False),); return super().chat(**k)
    f = llm.FallbackAdapter([Slow(), Slow()], max_retry_per_llm=0); closed = []
    class Base:
        llm = f
        async def llm_node(self, c, t, m):
            try:
                async with f.chat(chat_ctx=c) as r:
                    async for x in r: yield x
            finally: closed.append(1)
    class A(CutGuard, Base): pass
    async def one(t):
        c = llm.ChatContext.empty(); c.add_message(role="user", content=t)
        try: return [x async for x in A().llm_node(c, [], None)]
        except Exception as e: return type(e).__name__
    async def go(): return await asyncio.gather(one("cut"), one("down"))
    assert asyncio.run(go()) == [[SORRY], "APIConnectionError"]
    class Words:
        async def llm_node(self, *a):
            try:
                while True: yield text("la ")
            finally: closed.append(2)
    class W(CutGuard, Words): pass
    async def early():
        g = W().llm_node(llm.ChatContext.empty(), [], None); await g.__anext__(); await g.aclose(); return closed[-1]
    assert asyncio.run(early()) == 2
