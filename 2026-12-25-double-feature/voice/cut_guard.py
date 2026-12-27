"""A turn must not end in silence, or run a tool on half a number, because the model's reply was cut off.

class MyAgent(CutGuard, Base): ...      # put it first

- Tool calls wait until the reply has finished. If one stops midway, none of them runs (LiveKit would repair and run it) and the model is asked once more.
- If words were said and the promised action was lost, or the second try is empty too, the caller hears cut_line().
- Two calls where only the second was cut: LiveKit has already dropped it, so the first runs alone unless the limit is known.
- A reply cut by the token limit is noticed by its length: LiveKit drops the unfinished call and says nothing about it. The limit is read from the LLM's
  options where they hold one, or set cut_max_tokens. With neither, or if the provider reports no usage, words followed by a lost call still end in silence. So do words followed by a dropped connection. A limit on the provider's side
  that you don't know of stays invisible, and so does one on Gemini 4, whose replies can span several requests.
- If your agent has its own llm_node, call super().llm_node(...) in it and put it in a class behind this one: class MyAgent(CutGuard, MyBase). Agent.default.llm_node skips the guard.
Use one LLM object per session: with a shared FallbackAdapter another call can change which model's limit is read.
Costs: a tool call waits until the reply's stream has ended (with several calls the first waits for the last); one more request after an empty or cut reply. With a FallbackAdapter whose models are all cut, LiveKit's own retries come first, about 4 seconds. Not for replies that are JSON, and no use
with realtime (speech to speech) models, which don't go through llm_node.
To stay quiet on purpose, return None or raise StopResponse in the tool, or set cut_allow_silence."""
import contextlib, contextvars, inspect, logging
from livekit.agents import APIConnectionError, APIStatusError, llm
log = logging.getLogger("cut_guard")
MINE = contextvars.ContextVar("cut_guard_reply", default=None)

def unfinished(args: str) -> bool:
    """True when the JSON stops inside a string, list or object. Other damage (a stray comma, leaked tokens) is left for LiveKit to repair."""
    depth, text, skip = 0, False, False
    for c in args:
        if skip: skip = False
        elif text: skip, text = c == "\\", c != '"'
        elif c == '"': text = True
        elif c in "{[": depth += 1
        elif c in "}]": depth -= 1
    return text or depth > 0

def takes_arguments(tools) -> set[str]:
    """Tools that can't run without arguments. One whose arguments are all optional may rightly be called with none."""
    names = set()
    for t in tools:
        if isinstance(t, llm.RawFunctionTool): p = t.info.raw_schema.get("parameters") or {}
        elif isinstance(t, llm.FunctionTool): p = llm.utils.build_legacy_openai_schema(t, internally_tagged=True)["parameters"]
        else: continue
        if p.get("required"): names.add(t.info.name)
    return names

def limit_of(model) -> int | None:
    """The token limit given to a LiveKit LLM. Looks at private fields, so None when a plugin keeps it elsewhere. For a FallbackAdapter, that of the model now answering."""
    if getattr(model, "_llm_instances", None): return limit_of(getattr(model, "_active_instance", None))
    if type(model).__module__.startswith("livekit.plugins.google") and any(x in str(model.model) for x in ("gemini-4", "gemini-helium")): return None      # one reply can be several requests, each with the full limit
    o = getattr(model, "_opts", None); more = getattr(o, "extra_kwargs", None) or (o.get("extra_kwargs") if isinstance(o, dict) else None) or {}
    for k in ("max_completion_tokens", "max_output_tokens", "max_tokens"):
        for v in (getattr(o, k, None), more.get(k) if isinstance(more, dict) else None):
            if isinstance(v, int) and not isinstance(v, bool) and v > 0: return v
    return 1024 if type(model).__module__.startswith("livekit.plugins.anthropic") else None      # what that plugin sends when no limit is given

def cut_error(e) -> str | None:
    """'cut' or 'empty' when an LLM plugin raised because the reply was, which LiveKit passes on as an error while the caller hears nothing. Matches the wording of 1.9.7."""
    while e is not None:
        m = str(getattr(e, "message", ""))
        if m.startswith("response incomplete") or "was cut off (stop_reason=" in m: return "cut"      # OpenAI Responses; Anthropic
        if m.startswith("no response generated"): return "empty" if str(getattr(e, "body", "")).endswith("STOP") else "cut"      # Google, after its own retries
        e = e.__cause__
    return None

def answering(items, spoken: set[str]) -> str:
    """What this reply answers. Context added after the caller's words (looked-up facts, instructions) is skipped; something the agent has said is not."""
    for i in reversed(items):
        if i.type == "function_call_output": return "tool"
        if i.type == "message" and i.role == "user": return "user"
        if i.type == "message" and i.role == "assistant" and i.id in spoken: break
    return "start"

def handed_over(items, agent) -> bool:
    """True for a new agent's first reply in a call where the caller has already spoken."""
    try: past = agent.session.history.items
    except (AttributeError, RuntimeError): return False
    users = {i.id for i in past if i.type == "message" and i.role == "user"}
    if not users or any(i.type == "message" and i.role == "user" and i.id not in users for i in items): return False
    last = next((i for i in reversed(past) if i.type in ("message", "agent_handoff")), None)
    return last.type == "agent_handoff" and bool(last.old_agent_id)

class CutGuard:
    cut_max_tokens: int | None = None
    cut_allow_silence = False      # True for an agent that is told to say nothing at times

    def cut_line(self, after: str) -> str | None:
        """What to say when the reply was lost after 'user' speech, a 'tool' that has already run (so never ask for a repeat), or at the 'start'. None says nothing."""
        return {"user": "Sorry, I lost my place there. Could you say that again?", "tool": "Sorry, I lost my place for a second. Are you still there?"}.get(after)

    async def llm_node(self, chat_ctx, tools, model_settings):
        try: model = self.llm or self.session.llm
        except (AttributeError, RuntimeError): model = None      # not in a session
        cap = lambda: self.cut_max_tokens or limit_of(model)      # asked again as the reply comes in: a FallbackAdapter may have moved on
        if cap() is None and not getattr(self, "_cut_told", False): self._cut_told = True; log.warning("no token limit found on the LLM and cut_max_tokens is not set. If the provider has a limit, a reply cut by it after some words will not be noticed")
        needs = takes_arguments(tools); after = answering(chat_ctx.items, {i.id for i in getattr(getattr(self, "chat_ctx", None), "items", [])})
        if after != "tool" and handed_over(chat_ctx.items, self): after = "tool"
        failed = []; inner = getattr(model, "_llm_instances", None) or []      # a FallbackAdapter hides why each of its models failed
        MINE.set(failed)
        note = lambda e: None if e.recoverable or MINE.get() is not failed else failed.append(cut_error(e.error))
        for m in inner: m.on("error", note)
        try:
            async with contextlib.aclosing(self._cut_run(chat_ctx, tools, model_settings, cap, needs, after, failed)) as run:
                async for c in run: yield c
        finally:
            for m in inner: m.off("error", note)

    async def _cut_run(self, chat_ctx, tools, model_settings, cap, needs, after, failed):
        for attempt in (1, 2):
            said = capped = broken = False; held = []
            node = super().llm_node(chat_ctx, tools, model_settings)
            if inspect.isawaitable(node): node = await node
            if node is None: return
            if isinstance(node, str): yield node; return
            try:
                async for c in node:
                    if isinstance(c, llm.ChatChunk):
                        capped = capped or bool(c.usage and (n := cap()) and c.usage.completion_tokens >= n)
                        if c.delta and c.delta.tool_calls:      # copies: LiveKit's metrics read the same chunk
                            broken = broken or any(unfinished(t.arguments or "") or (t.name in needs and not (t.arguments or "").strip()) for t in c.delta.tool_calls)
                            held.append(c.model_copy(update={"delta": c.delta.model_copy(update={"content": None})}))
                            if not c.delta.content: continue
                            c = c.model_copy(update={"delta": c.delta.model_copy(update={"tool_calls": []})})
                        said = said or bool(c.delta and (c.delta.content or "").strip())
                    elif isinstance(c, str): said = said or bool(c.strip())
                    yield c
            except (APIStatusError, APIConnectionError) as e:
                kind = cut_error(e) or (any(failed) and ("cut" if "cut" in failed else "empty"))
                if not kind: raise
                if kind == "empty" and self.cut_allow_silence and not said: return
                capped = True
            finally:
                if hasattr(node, "aclose"): await node.aclose()
            if held and not broken and not capped:
                for c in held: yield c
                return
            lost = broken or capped
            if not lost and (said or self.cut_allow_silence): return
            log.warning("the model's reply was %s (try %d, after %s)%s", "cut off" if lost else "empty", attempt, after, "; no tool was run" if held else "")
            if said or capped: break      # words can't be taken back; the same limit would cut it again
        line = self.cut_line(after)
        if line: yield (" " if said else "") + line
