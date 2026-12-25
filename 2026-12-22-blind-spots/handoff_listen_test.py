"""python handoff_listen_test.py: four ways to write a handoff, 60 remarks spoken over the announcement by synthetic voices.
The remarks (listen/remarks.json) were written and labelled by a sub-agent that saw none of the code: 30 "go", 30 "stop".
Simulated clock, Piper voices, Silero voice detection, Parakeet recogniser. Writes listen/NAME_results.json; REMARKS=ordinary picks the second set."""
import asyncio, json, logging, os, sys
from concurrent.futures import ProcessPoolExecutor

WAYS = ("as documented", "update_agent in the tool", "disallow_interruptions", "listen")
SET = "listen/" + os.environ.get("REMARKS", "remarks") + ".json"
VOICES = [0, 75, 100, 125, 150, 200, 250, 300]


def one(a):
    logging.disable(logging.CRITICAL)
    import handoff_with_audio as h
    from handoff_listen import switch
    from livekit.agents import RunContext, function_tool
    from blindspots import pipeline
    from blindspots.realaudio import InlineLoop, kit
    from blindspots.run import run_call, timeline
    i, say, label, way, secs, spot = a
    h.DONE.clear(); answered, passed = [], []
    base = h.desk(way, secs)

    class Desk(base):
        if way == "listen":
            @function_tool
            async def to_billing(self, ctx: RunContext):
                """Hand over to billing."""
                return await switch(ctx, lambda: h.Billing(self.phone), work=asyncio.sleep(secs))

        async def llm_node(self, chat_ctx, tools, model_settings):
            users = [x for x in chat_ctx.items if x.type == "message" and x.role == "user"]
            if len(users) > 1: answered.append(users[-1].text_content)
            async for x in super().llm_node(chat_ctx, tools, model_settings): yield x

    billing = h.Billing

    class Billing(billing):
        async def llm_node(self, chat_ctx, tools, model_settings):
            passed.append([x.text_content for x in chat_ctx.items if x.type == "message" and x.role == "user"][-1:])
            async for x in super().llm_node(chat_ctx, tools, model_settings): yield x
    h.Billing = Billing

    rules = [{"hear": {"early": "putting you", "late": "please stay"}[spot], "say": say, "during": True, "delay": 0.5, "once": True},
             {"hear": "Front desk", "say": "I have a question about my bill.", "once": True}]
    r = run_call({"rules": rules, "limit": 25.0}, mods={"Agent": Desk, "pipeline": pipeline}, kit=kit(VOICES[i % 8], True, "parakeet"), loop_type=InlineLoop)
    h.Billing = billing
    return dict(i=i, say=say, label=label, way=way, tool_s=secs, spot=spot, voice=VOICES[i % 8], moved="billing" in h.DONE, first_agent_answered=any(map(remark, answered)), first_agent_got=answered, next_agent_got=[x for p in passed for x in p],
                output=[x["text"] for x in r["history"] if x["type"] == "output"], lines=[f"{t:.1f} {w}: {x}" for t, w, x in timeline(r)])


def remark(text: str) -> bool:
    """The caller asks about the bill, makes the remark, and says "Hello?" when nothing happens. Is this the remark?"""
    return "about my bill" not in text and text.strip(" .?!").lower() != "hello"


def heard(o) -> bool:
    """Did any agent get the caller's remark, and not just its last word or two?"""
    got = " ".join(dict.fromkeys(t for t in o["first_agent_got"] + o["next_agent_got"] if remark(t)))  # it can arrive as two turns
    return len(got.split()) >= 0.6 * len(o["say"].split())


def right(o) -> bool:
    return o["moved"] if o["label"] == "go" else o["first_agent_answered"] and not o["moved"]


if __name__ == "__main__":
    R = json.load(open(SET))
    n = int(sys.argv[1]) if len(sys.argv) > 1 else len(R)
    ways = sys.argv[2:] or WAYS
    jobs = [(i, r["say"], r["label"], w, s, p) for i, r in list(enumerate(R))[:: len(R) // n] for w in ways for s in (0.2, 6.0) for p in ("early", "late")]
    with ProcessPoolExecutor(4) as ex: out = list(ex.map(one, jobs, chunksize=4))
    f = SET.replace(".json", "_results.json")
    if len(ways) < len(WAYS) and os.path.exists(f):  # keep the other ways' calls
        out += [o for o in json.load(open(f)) if o["way"] not in ways]
    json.dump(out, open(f, "w"), indent=1)
    for w in WAYS: print(f"{w:26} remarks that needed an answer and reached an agent:", *(f"{p} {sum(heard(o) for o in out if (o['way'], o['label'], o['spot']) == (w, 'stop', p))}" for p in ("early", "late")))
    for w in WAYS:
        for lab in ("go", "stop"):
            print(f"{w:26}{lab:5}", *(f"| {s} s {p}: {sum(right(o) for o in x)}/{len(x)}" for s in (0.2, 6.0) for p in ("early", "late")
                                      for x in [[o for o in out if (o["way"], o["label"], o["tool_s"], o["spot"]) == (w, lab, s, p)]]))
