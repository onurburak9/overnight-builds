"""Run the 80 plays through a real model the way a LiveKit agent would call it: right, asked, time to first token, time to the end.

    export LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=...      # LiveKit Inference
    python bench/live_llm.py openai/gpt-4.1-mini [--n 20] [--at-once 2]

Makes one paid request per play. Anything else that is a livekit.agents.llm.LLM works too: import `run` and pass it in.
"""
import argparse, asyncio, json, math, statistics as st, sys, time
from pathlib import Path
from livekit.agents import llm

HERE = Path(__file__).resolve().parent
PLAYERS = {f"{t}{i}" for t in "OX" for i in range(1, 6)}
ACTS = {"move", "dribble", "pass", "handoff", "screen", "shoot", "mark"}


def clean(steps):
    """Same rule as clean() in lib/play.js: drop what the board could not run."""
    out = []
    xy = lambda v: isinstance(v, list) and len(v) == 2 and all(isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n) for n in v)
    for s in (steps if isinstance(steps, list) else [])[:20]:
        if not isinstance(s, dict) or s.get("act") not in ACTS:
            continue
        o = {"act": s["act"]}
        if isinstance(s.get("who"), str) and s["who"] in PLAYERS:
            o["who"] = s["who"]
        to = s.get("to")
        if o["act"] in ("pass", "handoff"):
            if not (isinstance(to, str) and to in PLAYERS):
                continue
            o["to"] = to
        elif xy(to):
            o["to"] = [min(50, max(0, to[0])), min(47, max(0, to[1]))]
        if o["act"] != "mark" and "who" not in o or o["act"] in ("move", "dribble") and "to" not in o:
            continue
        out.append(o)
    return out


def right(got, want):
    def same(a, b):
        return a is not None and (a == b if isinstance(b, str) else not isinstance(a, str) and math.dist(a, b) <= 3.5)
    return len(got) == len(want) and all(g["act"] == w["act"] and g.get("who") == w.get("who") and (w.get("to") is None or same(g.get("to"), w["to"])) for g, w in zip(got, want))


def parse(text):
    i, j = text.find("{"), text.rfind("}")
    try:
        a = json.loads(text[i:j + 1])
        return a if isinstance(a, dict) else {}
    except ValueError:
        return {}


async def run(model: llm.LLM, turns, system, at_once=2):
    gate = asyncio.Semaphore(at_once)

    async def one(t):
        async with gate:
            ctx = llm.ChatContext.empty(); ctx.add_message(role="system", content=system); ctx.add_message(role="user", content=t["user"])
            t0, first, text = time.perf_counter(), None, ""
            async with model.chat(chat_ctx=ctx) as stream:
                async for c in stream:
                    if c.delta and c.delta.content:
                        first = first or time.perf_counter() - t0; text += c.delta.content
            a = parse(text)
            return {"id": t["id"], "ok": right(clean(a.get("steps")), t["want"]), "ask": bool(a.get("ask")), "first": first, "end": time.perf_counter() - t0, "text": text}
    got = await asyncio.gather(*(one(t) for t in turns), return_exceptions=True)
    return [g for g in got if isinstance(g, dict)], [g for g in got if not isinstance(g, dict)]


def report(name, rows, failed):
    q = lambda k: (lambda v: f"{st.median(v):.2f} s, slowest tenth {sorted(v)[int(.9 * (len(v) - 1))]:.2f} s" if v else "n/a")([r[k] for r in rows if r[k] is not None])
    print(f"{name}: right {sum(r['ok'] for r in rows)} of {len(rows)}, asked {sum(r['ask'] for r in rows)}, wrong without asking {sum(not r['ok'] and not r['ask'] for r in rows)}, failed requests {len(failed)}")
    print(f"  first token {q('first')}; whole answer {q('end')}")
    if failed:
        print("  first failure:", repr(failed[0])[:200])


async def main():
    p = argparse.ArgumentParser(); p.add_argument("model"); p.add_argument("--n", type=int, default=80); p.add_argument("--at-once", type=int, default=2); p.add_argument("--out"); a = p.parse_args()
    from livekit.agents import inference, utils
    d = json.loads((HERE / "turns.json").read_text())
    async with utils.http_context.open() if hasattr(utils.http_context, "open") else _null():
        async with inference.LLM(a.model) as m:
            rows, failed = await run(m, d["turns"][: a.n], d["system"], a.at_once)
    report(a.model, rows, failed)
    if a.out:
        Path(a.out).write_text("\n".join(json.dumps(r) for r in rows) + "\n")


class _null:
    async def __aenter__(self): pass
    async def __aexit__(self, *a): pass


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
