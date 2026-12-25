"""python handoff_correction.py: the caller says "Wait, not billing, the pharmacy." during the announcement. Who gets the call, and does any
agent get those words? Scripted voices on the simulated clock, through LiveKit's own user-turn path. Writes handoff_correction.json."""
import json, logging
from blindspots import pipeline
from blindspots.run import run_call, timeline
import handoff_with_audio as h

SAYS = "Wait, not billing, the pharmacy."


def one(way: str, secs: float, at: float) -> dict:
    h.DONE.clear(); heard = []

    def spy(cls):
        class Spy(cls):
            async def llm_node(self, chat_ctx, tools, model_settings):
                last = [i for i in chat_ctx.items if i.type == "message" and i.role == "user"]
                if last and "pharmacy" in last[-1].text_content: heard.append(cls.__name__)
                async for x in super().llm_node(chat_ctx, tools, model_settings): yield x
        return Spy
    billing, h.Billing = h.Billing, spy(h.Billing)
    try:
        rules = [{"hear": "putting", "say": SAYS, "during": True, "delay": at, "once": True}, {"hear": "Front desk", "say": "I have a question about my bill.", "once": True}]
        r = run_call({"rules": rules, "limit": 25.0}, mods={"Agent": spy(h.desk(way, secs)), "pipeline": pipeline})
    finally:
        h.Billing = billing
    return dict(way=way, tool_s=secs, at=at, ends_with="Billing" if "billing" in h.DONE else "Desk", heard_by=heard[0] if heard else None, in_history=any("pharmacy" in x["text"] for x in r["history"] if x["type"] == "user"),
                lines=[f"{t:.1f} {w}: {x}" for t, w, x in timeline(r)])


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    out = [one(w, s, a) for w in h.WAYS for s in (0.2, 3.0, 6.0) for a in (0.5, 2.0)]
    json.dump(out, open("handoff_correction.json", "w"), indent=1)
    for o in out: print({k: v for k, v in o.items() if k != "lines"})
