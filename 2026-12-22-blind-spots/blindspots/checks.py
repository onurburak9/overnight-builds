"""The layers of checks. Each takes one call's result and returns a list of problems (empty = pass).

L1 tools      what a unit test asserts: which tools ran, in order, with which arguments
L2 record     what ended up in the clinic's system
L3 transcript a model reads the session's own history (judged outside; see judge.py)
L4 heard      the same model reads what was really played and said (judge.py)
L5 clock      timing rules on the audio
L6 mirror     does the session's history say the same as the audio that was played?
"""
from __future__ import annotations

import difflib
import json
import re

DEAD_AIR = 5.0      # s the caller waits for the agent to say anything
STOP_WITHIN = 1.0   # s the agent may keep talking once the caller starts
NOTICE = 0.5        # s it takes to notice the caller has started
HISTORY_SLACK = 2   # words the history may be off by at a cut


def expected_tools(want: dict, days: list[str]) -> list[tuple[str, dict]]:
    return [("find_slots", {"day": d}) for d in days] + [("book", want)]


def tools(result: dict, scenario: dict) -> list[str]:
    # ctx.update() stores a tool that reports progress a second time, as "<call id>_...": same run
    calls = [h for h in result["history"] if h["type"] == "call"]
    ids = {h["id"] for h in calls}
    got = [(h["name"], json.loads(h["args"])) for h in calls
           if not any(h["id"].startswith(i + "_") for i in ids)]
    exp = expected_tools(scenario["want"], scenario["days"])
    return [] if got == exp else [f"expected {len(exp)} calls ending in book({exp[-1][1]['day']}), got {got}"]


def record(result: dict, scenario: dict) -> list[str]:
    r = result["records"]
    if r == [scenario["want"]]:
        return []
    if not r:
        return ["no booking was made"]
    if len(r) > 1:
        return [f"{len(r)} bookings were made"]
    return [f"{k} is {r[0][k]!r}, should be {v!r}" for k, v in scenario["want"].items() if r[0].get(k) != v]


def spans(result: dict) -> tuple[list[tuple[float, float]], list[tuple[float, float, str]]]:
    """Agent audio spans (words merged when under 0.35 s apart) and caller spans."""
    from .phone import seconds
    agent: list[list[float]] = []
    for e in result["events"]:
        if e["kind"] == "agent_word":
            a, b = e["t"] - e.get("secs", seconds(e["word"])), e["t"]  # secs: measured, with real speech
            if agent and a - agent[-1][1] < 0.35:
                agent[-1][1] = b
            else:
                agent.append([a, b])
    caller, start = [], None
    for e in result["events"]:
        if e["kind"] == "caller_start":
            start = e
        elif e["kind"] == "caller_end":
            caller.append((start["t"], e["t"], e["text"]))
    return [tuple(x) for x in agent], caller


def clock(result: dict, scenario: dict) -> list[str]:
    agent, caller = spans(result)
    out = []
    end = next(e["t"] for e in result["events"] if e["kind"] == "hangup")
    who = next(e["who"] for e in result["events"] if e["kind"] == "hangup")
    if who == "timeout":
        out.append("the call never ended")
    for s, e, text in caller:
        if not text:
            continue
        for a, b in agent:
            if a < s and b - s > STOP_WITHIN:
                out.append(f"talked over the caller for {min(b, e) - s:.1f} s at {s:.0f} s")
            if s + NOTICE < a < e - 0.1:
                out.append(f"started talking while the caller was speaking at {a:.0f} s")
    # silence that is the agent's to fill: from the end of anyone's speech to the agent's next word
    marks = sorted([(b, "agent") for _, b in agent] + [(e, "caller") for _, e, t in caller if t])
    busy = tool_spans(result)
    for t, whose in marks:
        nxt = min([a for a, _ in agent if a > t - 0.01] + [s for s, _, _ in caller if s > t - 0.01] + [end])
        working = any(a < t + 0.5 and b > t for a, b in busy)
        if (whose == "caller" or working) and nxt - t > DEAD_AIR:
            out.append(f"{nxt - t:.1f} s of dead air at {t:.0f} s")
    if who == "agent":
        if any(e["kind"] == "agent_word" and not e["full"] and e["t"] > end - 0.05 for e in result["events"]):
            out.append("hung up in the middle of a word")
        if caller and end - caller[-1][1] < 0.3:
            out.append("hung up right after the caller spoke")
    return out


def tool_spans(result: dict) -> list[tuple[float, float]]:
    out, start = [], {}
    for e in result["events"]:
        if e["kind"] == "tool_start":
            start[e["name"]] = e["t"]
        elif e["kind"] in ("tool_end", "tool_error") and e["name"] in start:
            out.append((start.pop(e["name"]), e["t"]))
    return out


def plain(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def mirror(result: dict, scenario: dict) -> list[str]:
    """Words in the history that were never played, and words played that the history doesn't have.
    In production the played side is a transcript of the call recording."""
    wrote = plain(" ".join(h["text"] for h in result["history"] if h["type"] == "assistant").replace("Nguyen", "Win"))
    played = plain(" ".join(e["word"] for e in result["events"] if e["kind"] == "agent_word" and e["full"]))
    out = []
    for op, a, b, c, d in difflib.SequenceMatcher(None, wrote, played, autojunk=False).get_opcodes():
        if op != "equal" and max(b - a, d - c) > HISTORY_SLACK:
            out.append(f"history: {' '.join(wrote[a:b])!r}, played: {' '.join(played[c:d])!r}")
    return out


LAYERS = {"tools": tools, "record": record, "clock": clock, "mirror": mirror}


def run_all(result: dict, scenario: dict) -> dict[str, list[str]]:
    return {k: f(result, scenario) for k, f in LAYERS.items()}
