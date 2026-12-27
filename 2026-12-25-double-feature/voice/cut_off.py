"""A model reply that stops in the middle of a tool call: what does a LiveKit AgentSession do?
A local stand-in for the model's API streams the call and stops as each case says. python voice/cut_off.py [guard] [gateway] [-v]
Text only: no audio, no keys, no outside network. needs livekit-agents, livekit-plugins-openai, aiohttp"""
import asyncio, json, logging, sys
import livekit.agents
from aiohttp import web
from livekit.agents import Agent, AgentSession, function_tool, inference
from livekit.plugins import openai
from cut_guard import CutGuard
class Guarded(CutGuard, Agent): pass
logging.disable(logging.CRITICAL if "-v" not in sys.argv else 0)
FULL = '{"people":12,"day":"Friday"}'; CUT = FULL[:11]      # {"people":1
CASES = [("whole call", FULL, "tool_calls"), ("cut, provider says length", CUT, "length"), ("cut, provider says stop", CUT, "stop"), ("cut, provider says tool_calls", CUT, "tool_calls"), ("cut, stream ends with no reason", CUT, None), ("whole call, provider says length", FULL, "length"), ("some words, then cut, length", CUT, "length"), ("cut once, then whole, stop", CUT, "stop"), ("only words, long but whole", None, "stop")]
def plugin(url): return openai.LLM(model="m", api_key="none", base_url=url, max_completion_tokens=8)
def gateway(url): return inference.LLM("openai/gpt-4.1-mini", api_key="none", api_secret="none-none-none-none-none-none-none", base_url=url, extra_kwargs={"max_completion_tokens": 8})      # LiveKit Inference
async def run(name, args, why, A=Agent, make=plugin):
    calls, hits, heard = [], 0, []
    async def api(q):
        nonlocal hits
        hits += 1; body = await q.json(); r = web.StreamResponse(headers={"content-type": "text/event-stream"}); await r.prepare(q)
        async def send(delta, fin=None): await r.write(("data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [{"index": 0, "delta": delta, "finish_reason": fin}]}) + "\n\n").encode())
        if body["messages"][-1]["role"] == "tool": await send({"role": "assistant", "content": "Booked."}); await send({}, "stop")
        elif args is None: await send({"role": "assistant", "content": "What time on Friday?"}); await send({}, "stop")
        else:
            say = FULL if name.startswith('cut once') and hits > 1 else args
            if name.startswith("some words"): await send({"role": "assistant", "content": "Let me book that."})
            await send({"role": "assistant", "tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "book", "arguments": ""}}]})
            for i in range(0, len(say), 5): await send({"tool_calls": [{"index": 0, "function": {"arguments": say[i:i + 5]}}]})
            if why: await send({}, why)
        if why: await r.write(("data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [], "usage": {"completion_tokens": 8 if why == "length" else 7, "prompt_tokens": 9, "total_tokens": 17}}) + "\n\n").encode())
        if why: await r.write(b"data: [DONE]\n\n")
        return r
    app = web.Application(); app.router.add_post("/v1/chat/completions", api); R = web.AppRunner(app); await R.setup(); S = web.TCPSite(R, "127.0.0.1", 0); await S.start(); port = S._server.sockets[0].getsockname()[1]
    @function_tool
    async def book(people: int, day: str = "today") -> str:
        """Book a table."""
        calls.append((people, day)); return "done"
    err = []
    try:
        async with AgentSession(llm=make(f"http://127.0.0.1:{port}/v1")) as s:
            s.on("error", lambda e: err.append(type(getattr(e.error, "error", e.error)).__name__)); await s.start(A(instructions="x", tools=[book]))
            res = await asyncio.wait_for(s.run(user_input="A table for twelve on Friday"), 12)
            heard = [e.item.text_content for e in res.events if e.type == "message" and e.item.role == "assistant"]
    except Exception as e: err.append(type(e).__name__)
    await R.cleanup()
    return calls, heard, hits, err
async def main():
    A = Guarded if "guard" in sys.argv else Agent; print("livekit-agents", livekit.agents.__version__, "with the guard" if A is Guarded else "as it comes", "; asked for 12 on Friday")
    for c in CASES: calls, heard, hits, err = await run(*c, A, gateway if "gateway" in sys.argv else plugin); print(f"{c[0]:36} tool ran with {str(calls or 'nothing'):20} said {str(heard or 'nothing'):88} requests {hits}  errors {err or 'none'}")
if __name__ == "__main__": asyncio.run(main())
