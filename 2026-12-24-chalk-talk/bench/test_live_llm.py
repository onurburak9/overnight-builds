import asyncio, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import live_llm as L
from livekit.agents import llm
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
D = json.loads((L.HERE / "turns.json").read_text())


class Replay(llm.LLM):
    """Answers each turn from a recorded file, one turn failing."""
    def __init__(self, answers, broken=()): super().__init__(); self.a, self.broken = answers, broken
    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k): return S(self, chat_ctx=chat_ctx, tools=[], conn_options=conn_options)
class S(llm.LLMStream):
    async def _run(self):
        t = self._chat_ctx.items[-1].text_content; k = next(x["id"] for x in D["turns"] if x["user"] == t)
        if k in self._llm.broken: raise ValueError("no")
        for part in ("```json\n", json.dumps(self._llm.a[k]), "\n```"): self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", content=part)))


def recorded(name): return {(x := json.loads(l))["id"]: x for l in (L.HERE / f"llm/{name}.jsonl").read_text().splitlines()}

def test_same_score_as_the_node_scorer():  # results/play.txt says 75 of 80
    rows, failed = asyncio.run(L.run(Replay(recorded("out_play_said")), D["turns"], D["system"], 8))
    assert sum(r["ok"] for r in rows) == 75 and not failed and all(r["first"] is not None for r in rows)

def test_a_failed_request_is_counted_not_scored():
    rows, failed = asyncio.run(L.run(Replay(recorded("out_play_said"), {"h01"}), D["turns"][:5], D["system"]))
    assert len(rows) == 4 and len(failed) == 1

def test_junk_answers():
    assert L.parse("sorry") == {} and L.parse("[1]") == {} and L.clean("x") == [] and L.clean([{"act": "move", "who": "O9", "to": [1, 2]}, {"act": "move", "who": "O1", "to": [True, 1]}, None]) == []
