import asyncio, logging
import pytest
from livekit.agents import RunContext, function_tool
from blindspots import pipeline
from blindspots.run import run_call
from handoff_listen import goes_on, switch
import handoff_with_audio as h


@pytest.mark.parametrize("words", ["", "Okay, thanks.", "Mm-hmm.", "Great, thank you so much.", "Okay, I'll wait.", "Uh-huh", "Alright, sounds good."])
def test_goes_on(words): assert goes_on(words)


@pytest.mark.parametrize("words", ["Okay wait", "Wait, not billing.", "No thanks", "Thanks, but no", "How long?", "Yes, but is it free?", "Thanksgiving", "Okay. And the pharmacy?", "No", "Okay?", "555 1234", "\u041d\u0435\u0442, \u043f\u043e\u0434\u043e\u0436\u0434\u0438\u0442\u0435", "okay " * 40 + "wait", "that's fine by me i'll stay on the line " * 200 + "no", "Um", "just a second"])
def test_needs_an_answer(words): assert not goes_on(words)


def call(says, secs=0.2, at=0.5, real=False, fails=False):
    logging.disable(logging.CRITICAL); h.DONE.clear(); heard = []

    async def work():
        await asyncio.sleep(secs)
        if fails: raise RuntimeError("the look-up failed")

    class Desk(h.desk("listen", secs)):
        @function_tool
        async def to_billing(self, ctx: RunContext):
            """Hand over to billing."""
            return await switch(ctx, lambda: h.Billing(self.phone), work=work())

        async def llm_node(self, chat_ctx, tools, model_settings):
            heard.append([i.text_content for i in chat_ctx.items if i.type == "message" and i.role == "user"][-1:])
            async for x in super().llm_node(chat_ctx, tools, model_settings): yield x
    rules = [{"hear": "putting", "say": says, "during": True, "delay": at, "once": True}] if says else []
    r = run_call({"rules": [*rules, {"hear": "Front desk", "say": "I have a question about my bill.", "once": True}], "limit": 22.0}, mods={"Agent": Desk, "pipeline": pipeline}, real_time=real)
    return "billing" in h.DONE, [x for x in heard if x == [says]], r


@pytest.mark.parametrize("secs", [0.2, 6.0])
@pytest.mark.parametrize("says", [None, "Okay, thanks.", "Mm-hmm."])
def test_thanks_goes_through(says, secs):
    assert call(says, secs)[0]


@pytest.mark.parametrize("secs", [0.2, 6.0])
@pytest.mark.parametrize("at", [0.5, 2.0, 3.5])
def test_correction_reaches_the_first_agent(secs, at):
    moved, heard, r = call("Wait, not billing, the pharmacy.", secs, at)
    assert not moved and heard


def test_failed_work_switches_nobody():
    moved, _, r = call(None, fails=True)
    assert not moved


def test_no_listeners_left():
    import handoff_listen
    seen = []
    real = handoff_listen.switch

    async def spy(ctx, *a, **k):
        count = lambda: sum(len(ctx.session._events.get(e, ())) for e in ("user_input_transcribed", "user_state_changed", "close"))
        before = count()
        try: return await real(ctx, *a, **k)
        finally: seen.append((before, count()))
    globals()["switch"] = spy
    try: call("Okay, thanks.")
    finally: globals()["switch"] = real
    assert len(seen) == 1 and seen[0][0] == seen[0][1]


def scripted(rules, desk_llm=None, secs=0.2, limit=22.0, hook=None):
    logging.disable(logging.CRITICAL); h.DONE.clear(); made = []

    class Desk(h.desk("listen", secs)):
        @function_tool
        async def to_billing(self, ctx: RunContext):
            """Hand over to billing."""
            if hook: asyncio.ensure_future(hook(ctx.session, self.phone))
            def make(): made.append(1); return h.Billing(self.phone)
            return await switch(ctx, make, work=asyncio.sleep(secs))
    if desk_llm: Desk.llm_node = desk_llm(Desk)
    r = run_call({"rules": [*rules, {"hear": "Front desk", "say": "I have a question about my bill.", "once": True}], "limit": limit}, mods={"Agent": Desk, "pipeline": pipeline})
    return len(made), "billing" in h.DONE, r


def test_model_calls_the_tool_twice():
    from livekit.agents import llm
    def again(cls):
        old = cls.llm_node
        async def node(self, chat_ctx, tools, model_settings):
            last = [i for i in chat_ctx.items if i.type == "message" and i.role == "user"][-1:]
            if last and "thanks" in last[0].text_content:
                yield llm.ChatChunk(id="2", delta=llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name="to_billing", arguments="{}", call_id="c2")]))
            else:
                async for x in old(self, chat_ctx, tools, model_settings): yield x
        return node
    made, moved, r = scripted([{"hear": "putting", "say": "Okay, thanks.", "during": True, "delay": 0.5, "once": True}], again, secs=6.0)
    assert (made, moved) == (1, True)


def test_typed_correction():
    async def types(session, phone):
        await asyncio.sleep(1.0)
        await session.interrupt()
        session.generate_reply(user_input="Wait, not billing.")
    assert scripted([], hook=types)[:2] == (0, False)


def test_hang_up_while_waiting():
    async def hangs(session, phone):
        await asyncio.sleep(3.0)
        await phone.hang_up("caller")
    assert scripted([], secs=6.0, hook=hangs)[:2] == (0, False)


@pytest.mark.parametrize("says,want", [("Okay, thanks.", (1, True)), ("Wait, not billing, the pharmacy.", (0, False))])
def test_with_preemptive_generation(says, want, monkeypatch):
    """On by default in LiveKit; the other tests have it off."""
    from blindspots import run
    real = run.AgentSession

    def session(**kw):
        kw["turn_handling"] = kw["turn_handling"] | {"preemptive_generation": {"enabled": True}}
        return real(**kw)
    monkeypatch.setattr(run, "AgentSession", session)
    assert scripted([{"hear": "putting", "say": says, "during": True, "delay": 0.5, "once": True}])[:2] == want


def test_page_numbers_match_the_calls():
    import json
    from handoff_listen_test import heard
    page = json.load(open("data.json"))["listen"]
    for name in ("ordinary", "remarks"):
        o = json.load(open(f"listen/{name}_results.json"))
        for row in page[name]:
            x = [c for c in o if c["way"] == row["way"]]
            assert row["through"] == [sum(c["moved"] for c in x if c["label"] == "go"), sum(c["label"] == "go" for c in x)]
            assert row["heard"] == [sum(heard(c) for c in x if c["label"] == "stop"), sum(c["label"] == "stop" for c in x)]
