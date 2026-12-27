"""The same question as cut_off.py for the Anthropic and Google plugins. python voice/cut_off_more.py [guard] [hangup]
Local stand-ins for both APIs, text only. needs livekit-plugins-anthropic, livekit-plugins-google"""
import asyncio, json, logging, os, sys
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
import livekit.agents
from aiohttp import web
from livekit.agents import Agent, AgentSession, function_tool
from livekit.agents.types import NOT_GIVEN
from cut_guard import CutGuard
class Guarded(CutGuard, Agent): pass
FULL, CUT, WORDS = '{"people":12,"day":"Friday"}', '{"people":1', "Let me book that."
# name: (blocks of the reply, how it ends, limit given by the user). A block is words or a tool's name and arguments.
A_CASES = {"whole call": ([("book", FULL)], "tool_use", None), "cut call": ([("book", CUT)], "max_tokens", None), "words, then a cut call": ([WORDS, ("book", CUT)], "max_tokens", None),
  "a whole call, then a cut one": ([("cancel", '{"day":"Monday"}'), ("book", CUT)], "max_tokens", None), "words cut by the limit": (["I have a table at seven and one at"], "max_tokens", None),
  "words cut by the limit, limit set": (["I have a table at seven and one at"], "max_tokens", 300), "cut once, then whole": ([("book", CUT)], "once", None),
  "line drops in the call": ([("book", CUT)], "drop", None), "words, line drops in the call": ([WORDS, ("book", CUT)], "drop", None)}
G_CASES = {"whole call": ([("book", FULL)], "STOP", None), "limit, nothing arrived": ([], "MAX_TOKENS", None), "words, then the limit": ([WORDS], "MAX_TOKENS", None), "words, then the limit, limit set": ([WORDS], "MAX_TOKENS", 300),
  "call could not be read": ([], "MALFORMED_FUNCTION_CALL", None), "words, then it could not be read": ([WORDS], "MALFORMED_FUNCTION_CALL", None)}
async def run(kind, name, A=Agent):
    blocks, end, limit = (A_CASES if kind == "anthropic" else G_CASES)[name]; ran, hits, errs, said, t0 = [], 0, [], [], asyncio.get_event_loop().time()
    async def api(q):
        nonlocal hits
        hits += 1; body = await q.json(); r = web.StreamResponse(headers={"content-type": "text/event-stream"}); await r.prepare(q); now, how = blocks, end
        last = (body.get("messages") or body.get("contents"))[-1]; answered = "tool_result" in json.dumps(last) or "functionResponse" in json.dumps(last)
        if answered: now, how = ["Done."], "end_turn" if kind == "anthropic" else "STOP"
        elif end == "once": now, how = ([("book", FULL)], "tool_use") if hits > 1 else (blocks, "max_tokens")
        if kind == "google":
            async def send(parts, fin=None, n=7): await r.write(("data: " + json.dumps({"candidates": [{"index": 0, "content": {"role": "model", "parts": parts}, **({"finishReason": fin} if fin else {})}], "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": n, "totalTokenCount": 9 + n}}) + "\r\n\r\n").encode())
            for b in now: await send([{"text": b}] if isinstance(b, str) else [{"functionCall": {"name": b[0], "args": json.loads(b[1])}}])
            await send([], how, limit or 700 if how == "MAX_TOKENS" else 7); return r
        async def ev(t, **k): await r.write(f"event: {t}\ndata: {json.dumps({'type': t, **k})}\n\n".encode())
        await ev("message_start", message={"id": "m1", "type": "message", "role": "assistant", "model": "m", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 9, "output_tokens": 1}})
        for i, b in enumerate(now):
            t = isinstance(b, str); await ev("content_block_start", index=i, content_block={"type": "text", "text": ""} if t else {"type": "tool_use", "id": f"t{hits}{i}", "name": b[0], "input": {}})
            await ev("content_block_delta", index=i, delta={"type": "text_delta", "text": b} if t else {"type": "input_json_delta", "partial_json": b[1]})
            if how == "drop" and not t: return r
            await ev("content_block_stop", index=i)
        await ev("message_delta", delta={"stop_reason": how, "stop_sequence": None}, usage={"output_tokens": body["max_tokens"] if how == "max_tokens" else 7}); await ev("message_stop"); return r
    app = web.Application(); app.router.add_post("/{x:.*}", api); R = web.AppRunner(app); await R.setup(); S = web.TCPSite(R, "127.0.0.1", 0); await S.start(); url = f"http://127.0.0.1:{S._server.sockets[0].getsockname()[1]}"
    @function_tool
    async def book(people: int, day: str = "today") -> str: "Book a table."; ran.append(("book", people, day)); return "done"
    @function_tool
    async def cancel(day: str) -> str: "Cancel a table."; ran.append(("cancel", day)); return "done"
    if kind == "anthropic": from livekit.plugins import anthropic; model = anthropic.LLM(model="m", api_key="none", base_url=url, max_tokens=limit or NOT_GIVEN)
    else: from livekit.plugins import google; from google.genai import types; model = google.LLM(model="gemini-2.5-flash", api_key="none", http_options=types.HttpOptions(base_url=url), max_output_tokens=limit or NOT_GIVEN)
    try:
        async with AgentSession(llm=model) as s:
            s.on("error", lambda e: errs.append(str(getattr(e.error, "error", e.error))[:110])); s.on("conversation_item_added", lambda e: said.append(e.item.text_content) if e.item.type == "message" and e.item.role == "assistant" else None); await s.start(A(instructions="x", tools=[book, cancel]))
            await asyncio.wait_for(s.run(user_input="A table for twelve on Friday, and drop Monday"), 40)
    except Exception as e: errs.append(repr(e)[:110])
    await R.cleanup(); return ran, said, hits, errs, asyncio.get_event_loop().time() - t0
async def hangs_up(A, n=6):
    """Every reply is a cut call (Anthropic). After how many caller turns does LiveKit close the session? None if it is still open after n."""
    from livekit.plugins import anthropic
    async def api(q):
        body=await q.json(); r=web.StreamResponse(headers={"content-type":"text/event-stream"}); await r.prepare(q)
        async def ev(t,**k): await r.write(f"event: {t}\ndata: {json.dumps({'type':t,**k})}\n\n".encode())
        await ev("message_start",message={"id":"m","type":"message","role":"assistant","model":"m","content":[],"stop_reason":None,"stop_sequence":None,"usage":{"input_tokens":9,"output_tokens":1}})
        await ev("content_block_start",index=0,content_block={"type":"tool_use","id":"t","name":"book","input":{}}); await ev("content_block_delta",index=0,delta={"type":"input_json_delta","partial_json":'{"people":1'}); await ev("content_block_stop",index=0)
        await ev("message_delta",delta={"stop_reason":"max_tokens","stop_sequence":None},usage={"output_tokens":1024}); await ev("message_stop"); return r
    app=web.Application(); app.router.add_post("/{x:.*}",api); R=web.AppRunner(app); await R.setup(); S=web.TCPSite(R,"127.0.0.1",0); await S.start()
    @function_tool
    async def book(people:int): "Book."
    closed=[];turn=0
    async with AgentSession(llm=anthropic.LLM(model="m",api_key="x",base_url=f"http://127.0.0.1:{S._server.sockets[0].getsockname()[1]}")) as s:
        s.on("close",lambda e:closed.append(turn) if e.reason.value == "error" else None); await s.start(A(instructions="x",tools=[book]))
        for turn in range(1,n+1):
            try: await asyncio.wait_for(s.run(user_input="twelve"),10)
            except Exception as e: pass
            await asyncio.sleep(.1)
            if closed: break
    await R.cleanup(); return closed[0] if closed else None
async def main():
    A = Guarded if "guard" in sys.argv else Agent; todo = [(k, n) for k, c in (("anthropic", A_CASES), ("google", G_CASES)) for n in c]
    if "hangup" in sys.argv: print("every reply cut: LiveKit closed the session on turn", await hangs_up(A)); return
    print("livekit-agents", livekit.agents.__version__, "with the guard" if A is Guarded else "as it comes")
    for (k, n), (ran, said, hits, errs, sec) in zip(todo, await asyncio.gather(*(run(k, n, A) for k, n in todo))): print(f"{k:9} {n:34} ran {ran or 'nothing'}  said {said or 'nothing'}  requests {hits} in {sec:.1f} s  errors {len(errs)} {errs[:1] or ''}")
if __name__ == "__main__": logging.disable(logging.CRITICAL if "-v" not in sys.argv else 0); asyncio.run(main())
