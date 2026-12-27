"""python -m pytest voice  (needs livekit-agents)"""
import asyncio, json, os, random, sys, pytest
sys.path.insert(0, os.path.dirname(__file__))
from slots import Slots
def make(**k): return Slots({x: {} for x in "abcd"} | {"no": {}}, lambda k, v: f"{k} {v}", frozenset({"no"}), **k)

def test_only_what_is_named_moves():
    rnd = random.Random(1)
    for _ in range(3000):
        s = make(values={k: rnd.randrange(9) for k in "abcd" if rnd.random() < .6}); was = dict(s.values)
        st = {k: rnd.randrange(9) for k in "abcd" if rnd.random() < .3}; cl = [k for k in "abcd" if rnd.random() < .2]; c = s.change(st, cl)
        for k in "abcd":
            assert s.values.get(k) == (st[k] if k in st else None if k in cl else was.get(k))
        assert bool(c.say) == (s.values != was)
        if s.values != was: s.undo(); assert s.values == was

def test_put_it_back_lists_and_start_over():
    s = make(); s.change({"a": 7, "no": ["x"]}); c = s.change({"no": ["y"]}, ["a"]); assert s.values == {"no": ["x", "y"]} and s.earlier == {"a": 7} and c.say == "no ['y'], no longer a 7"
    c = s.change(remove={"no": ["x"]}); assert s.values == {"no": ["y"]} and c.say == "no longer no ['x']"; s.change({"a": 7}); s.change({"a": 8}); assert s.earlier["a"] == 7
    s.change({"b": 1}, start_over=True); assert s.values == {"b": 1} and s.earlier == {}; s.undo(); assert s.values == {"no": ["y"], "a": 8}
    c = s.change({"a": 8}); assert c.say == "" and c.same == "a 8"; assert s.change({"zzz": 1}).unknown == ["zzz"] and s.change({}).say == ""

def test_undo_takes_back_the_whole_turn():
    s = make(values={"a": 1, "b": 1}); s.change({"a": 2}, turn="t1"); s.change({"b": 2}, turn="t1"); s.change({"c": 3}, turn="t2")
    s.undo(); assert s.values == {"a": 2, "b": 2}; s.undo(); assert s.values == {"a": 1, "b": 1}; assert s.undo() == ""

def test_a_refused_change_changes_nothing():
    s = make(check=lambda v: "too big" if v.get("a", 0) > 8 else None, values={"b": 1})
    with pytest.raises(ValueError): s.change({"a": 9}, ["b"])
    assert s.values == {"b": 1} and not s.undo()

def test_bad_arguments_change_nothing():
    I, L = {"type": "integer", "minimum": 1}, {"type": "array", "items": {"type": "string"}}
    s = Slots({"n": I, "t": L, "o": {"enum": ["x", "y"]}}, lambda k, v: k + 1 if v == ["boom"] else k, frozenset({"t"}), values={"n": 4, "t": ["a"]}); was = {"n": 4, "t": ["a"]}
    for bad in ({"set": {"n": "four"}}, {"set": {"n": True}}, {"set": {"n": 0}}, {"set": {"t": "fish"}}, {"set": {"t": 5}}, {"set": {"t": [1]}}, {"set": {"o": "z"}}, {"set": "n=5"}, {"clear": "n"}, {"start_over": "false"}, {"remove": ["a"]}, {"remove": {"t": "a"}}):
        with pytest.raises(ValueError): s.change(**bad)
        assert s.values == was
    with pytest.raises(TypeError): s.change({"t": ["boom"]}, ["t"])      # a phrase that fails leaves the slots alone too
    assert s.values == was and s.undo() == ""

lk = pytest.importorskip("livekit.agents")
from livekit.agents import AgentSession, llm
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS

class Script(llm.LLM):
    """Plays back tool calls, then repeats the tools' confirm text."""
    def __init__(self, turns): super().__init__(); self.turns = list(turns); self.seen = []
    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k): return Stream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)
class Stream(llm.LLMStream):
    async def _run(self):
        last = self._chat_ctx.items[-1]
        if last.type == "function_call_output":
            self._llm.seen.append(last.output); d = llm.ChoiceDelta(role="assistant", content="ok")
        else: d = llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name=n, arguments=json.dumps(a), call_id=f"c{random.random()}") for n, a in self._llm.turns.pop(0)])
        self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=d))

def talk(*turns):
    from agent import BookingAgent
    async def go():
        m, a = Script(turns), BookingAgent()
        async with AgentSession(llm=m) as s:
            await s.start(a)
            for i in range(len(turns)): await s.run(user_input=f"turn {i}")
        return a.slots, m.seen
    return asyncio.run(go())

def test_two_changes_in_one_turn_both_survive():
    s, _ = talk([("change_request", {"set": {"day": "Friday", "time": "19:00", "people": 4}})], [("change_request", {"set": {"time": "20:00"}}), ("change_request", {"set": {"people": 5}})])
    assert s.values == {"day": "Friday", "time": "20:00", "people": 5}

def test_confirm_text_reaches_the_model_and_undo():
    s, seen = talk([("change_request", {"set": {"day": "Friday", "area": "the park"}})], [("change_request", {"set": {}, "clear": ["area"]})], [("undo_change", {})])
    assert "no longer near the park" in seen[1] and "earlier" in seen[1] and s.values["area"] == "the park"

def test_a_refusal_reaches_the_model():
    s, seen = talk([("change_request", {"set": {"people": 12}})]); assert "up to 8" in seen[0] and s.values == {}

def test_undo_covers_both_calls_of_one_turn():
    s, seen = talk([("change_request", {"set": {"time": "19:00", "people": 4}})], [("change_request", {"set": {"time": "20:00"}}), ("change_request", {"set": {"people": 5}})], [("undo_change", {})])
    assert s.values == {"time": "19:00", "people": 4} and "19:00" in seen[-1]

def test_repeating_a_value_is_not_a_misunderstanding():
    _, seen = talk([("change_request", {"set": {"day": "Friday"}})], [("change_request", {"set": {"day": "Friday"}})]); assert "already so: on Friday" in seen[1] and "confirm" not in seen[1]

def test_letters_and_false_strings():
    s, seen = talk([("change_request", {"set": {"ruled_out": ["thai"], "people": 4}})], [("change_request", {"set": {"ruled_out": "fish"}})], [("change_request", {"start_over": "false", "set": {"day": "Saturday"}})])
    assert s.values == {"ruled_out": ["thai"], "people": 4} and all("Not changed" in x for x in seen[1:])
