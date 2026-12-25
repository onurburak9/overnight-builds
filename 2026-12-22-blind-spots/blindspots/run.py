"""Run one scripted call on a real AgentSession, in virtual time."""
from __future__ import annotations

import asyncio
import copy
import importlib.util
import logging
import random
import re
import sys
import time
from pathlib import Path
from unittest import mock

from livekit.agents import AgentSession, llm
from livekit.agents.voice.transcription.synchronizer import TranscriptSynchronizer
from opentelemetry.sdk import trace as otel_sdk_trace

from . import virtual_time as vt
from .phone import Backend, Caller, Ears, FakeSTT, FakeTTS, FakeVAD, Log, Mic, Phone

HERE = Path(__file__).parent
MUTABLE = ("pipeline", "agent")


class NoLLM(llm.LLM):
    def chat(self, **kw):
        raise AssertionError("the chain never calls a language model")


def load(edits: list[dict] | None = None, version: int = 1) -> dict:
    """Import agent.py and pipeline.py with text edits applied: [{file, old, new}]. version=2 adds agent2.py."""
    mods = {}
    for name in MUTABLE:
        src = (HERE / f"{name}.py").read_text()
        for e in edits or []:
            if e["file"] == name:
                assert src.count(e["old"]) == 1, f"edit must match once in {name}: {e['old']!r} ({src.count(e['old'])})"
                src = src.replace(e["old"], e["new"])
        if name == "agent":
            src = src.replace("from . import pipeline", "")
        spec = importlib.util.spec_from_loader(f"mut_{name}", loader=None)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod.__name__] = mod
        if name == "agent":
            mod.pipeline = mods["pipeline"]
        exec(compile(src, f"{name}.py", "exec"), mod.__dict__)
        mods[name] = mod
    mods["Agent"] = mods["agent"].ClinicAgent
    for v in range(2, version + 1):
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(f"mut_agent{v}", loader=None))
        sys.modules[f"mut_agent{v}"] = mod
        src = (HERE / f"agent{v}.py").read_text().replace("from .agent import", "from mut_agent import")
        src = src.replace("from .agent2 import", "from mut_agent2 import").replace("from . import agent2 as v2", "import mut_agent2 as v2")
        src = re.sub(r"from \.agent([3-9]) import", r"from mut_agent\1 import", src)
        exec(compile(src, f"agent{v}.py", "exec"), mod.__dict__)
        mods["Agent"] = getattr(mod, f"ClinicAgentV{v}")
    return mods


def jitter(scenario: dict, seed: int) -> dict:
    """The same call with every delay moved a little (about 20% either way). Seed 0 leaves it alone."""
    if not seed:
        return scenario
    rnd = random.Random(f"{seed}")
    j = lambda x: round(x * rnd.uniform(0.8, 1.2), 3)  # noqa: E731
    s = copy.deepcopy(scenario)
    b, c, t = s.setdefault("backend", {}), s.setdefault("caller", {}), s.setdefault("tts", {})
    b["find_s"], b["book_s"] = j(b.get("find_s", 0.4)), j(b.get("book_s", 0.8))
    c["stt_delay"], t["ttfb"] = j(c.get("stt_delay", 0.25)), j(t.get("ttfb", 0.15))
    for rule in s["rules"]:
        for k in ("wait", "delay", "noise"):
            if k in rule or k == "wait":
                rule[k] = j(rule.get(k, 0.7))
        if "parts" in rule:
            rule["parts"] = [(txt, j(p)) for txt, p in rule["parts"]]
    return s


class Scripted:
    """The parts around the agent: scripted ears and voice. realaudio.py has the same with real models."""

    def __init__(self, log: Log, scenario: dict) -> None:
        self.phone, self.vad, self.stt = Phone(log), FakeVAD(Ears()), FakeSTT()
        self.tts, self.mic = FakeTTS(**scenario.get("tts", {})), Mic()
        self.caller = Caller(self.phone, self.vad, self.stt, log, scenario["rules"], **scenario.get("caller", {}))


async def _call(mods: dict, scenario: dict, limit: float = 240.0, kit=Scripted) -> dict:
    log = Log()
    k, backend = kit(log, scenario), Backend(log, **scenario.get("backend", {}))
    phone = k.phone
    session = AgentSession(
        vad=k.vad, stt=k.stt, llm=NoLLM(), tts=k.tts, user_away_timeout=scenario.get("away", 8.0),
        aec_warmup_duration=None,
        turn_handling={"turn_detection": "vad", "preemptive_generation": {"enabled": False},
                       "endpointing": {"min_delay": 0.5, "max_delay": 3.0},
                       "interruption": {"mode": "vad"}})
    sync = TranscriptSynchronizer(next_in_chain_audio=mods["pipeline"].Speaker(phone), next_in_chain_text=None)
    session.input.audio = k.mic
    session.output.audio, session.output.transcription = sync.audio_output, sync.text_output
    agent = mods["Agent"](backend, phone)
    session.on("agent_state_changed", lambda e: log.add("agent_state", state=e.new_state))
    session.on("agent_false_interruption", lambda e: log.add("false_interruption", resumed=e.resumed))
    session.on("error", lambda e: log.add("session_error", source=type(e.source).__name__, error=str(e.error)[:200]))
    await session.start(agent, record=False)
    tasks = [asyncio.create_task(phone.run()),
             asyncio.create_task(k.caller.run())]
    timed_out = False
    try:
        await asyncio.wait_for(phone.closed.wait(), scenario.get("limit", limit))
    except asyncio.TimeoutError:
        timed_out = True
        await phone.hang_up("timeout")
    try:
        await asyncio.wait_for(agent.on_caller_gone(), 30)
    except (asyncio.TimeoutError, RuntimeError) as e:
        log.add("close_error", error=repr(e))
    await asyncio.wait_for(session.aclose(), 30)
    await sync.aclose()
    for t in tasks:
        t.cancel()
    errs = [t.exception() for t in tasks if t.done() and not t.cancelled() and t.exception()]
    history = []
    for i in session.history.items:
        if i.type == "message":
            history.append({"type": i.role, "text": i.text_content or "", "interrupted": i.interrupted})
        elif i.type == "function_call":
            history.append({"type": "call", "name": i.name, "args": i.arguments, "id": i.call_id})
        elif i.type == "function_call_output":
            history.append({"type": "output", "name": i.name, "text": i.output, "error": i.is_error})
    return {"events": list(log), "records": backend.records, "history": history, "timed_out": timed_out,
            "errors": [repr(e) for e in errs], "kit": k}


def run_call(scenario: dict, edits: list[dict] | None = None, mods: dict | None = None, seed: int = 0,
             real_time: bool = False, version: int = 1, kit=Scripted, loop_type=vt._VirtualTimeLoop) -> dict:
    scenario = jitter(scenario, seed)
    mods = mods or load(edits, version)
    if real_time:  # the ordinary clock: a 60 s call takes 60 s. Used to confirm findings.
        return asyncio.run(_call(mods, scenario, kit=kit))
    loop = loop_type()
    asyncio.set_event_loop(loop)
    with (mock.patch.object(time, "time", vt._now), mock.patch.object(time, "time_ns", vt._now_ns),
          mock.patch.object(time, "perf_counter", vt._perf),
          mock.patch.object(otel_sdk_trace, "time_ns", vt._now_ns), vt._patched_model_clocks()):
        try:
            return loop.run_until_complete(_call(mods, scenario, kit=kit))
        finally:
            for t in asyncio.all_tasks(loop):
                t.cancel()
            loop.run_until_complete(asyncio.sleep(0))
            loop.close()


def timeline(result: dict) -> list[tuple[float, str, str]]:
    """(time, who, words) lines: what was said out loud, agent words from played audio."""
    out: list[list] = []
    for e in result["events"]:
        if e["kind"] == "agent_word":
            w = e["word"] if e["full"] else e["word"][: max(1, len(e["word"]) // 2)] + "-"
            if out and out[-1][1] == "agent" and e["t"] - out[-1][3] < 1.2:
                out[-1][2] += " " + w
                out[-1][3] = e["t"]
            else:
                out.append([e["t"], "agent", w, e["t"]])
        elif e["kind"] == "caller_start":
            out.append([e["t"], "caller", e["text"] or "(noise)", 1e9])
        elif e["kind"] in ("tool_start", "tool_end", "tool_error", "hangup", "caller_gave_up"):
            out.append([e["t"], e["kind"], str({k: v for k, v in e.items() if k not in ("t", "kind")}), 1e9])
    return [(a, b, c) for a, b, c, _ in out]


logging.getLogger("livekit").setLevel(logging.ERROR)
