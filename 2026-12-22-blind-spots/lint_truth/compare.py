"""Does handoff_lint.py say what really happens? Runs all 40 tools in blind.py with handoff_check.py, silent and with three remarks, about 20 s.

    python lint_truth/compare.py        # XX marks a disagreement
blind.py was written by an agent that never saw the linter. blind_result.txt is the first run, before the one miss was fixed."""
import asyncio, logging, pathlib, sys
HERE = pathlib.Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from livekit.agents import llm
import blind, handoff_check as h, handoff_lint as L

logging.disable(logging.CRITICAL)


def verdicts() -> dict[str, str]:
    p, out = L.Project(L.load([str(HERE / "blind.py")])[0]), {}
    for *_, fn, safe in p.report():
        out[fn] = "ok" if safe and out.get(fn) != "flag" else "flag"
    return {fn: "can't tell" for _, _, fn, _ in p.unknown()} | out


async def truth() -> dict[str, bool]:
    names = sorted(llm.ToolContext(blind.Desk().tools).function_tools)
    jobs = [(n, at, blind.Desk()) for n in names for at in (None, 0.5, 1.5, 2.5)]
    with h._stand_ins([a for *_, a in jobs]):
        got = await asyncio.gather(*(h._call(a, n, None, h.SAYS, at, "Okay, thanks.", 13.0, 0.0, {}) for n, at, a in jobs))
    out = {}
    for n in names:
        quiet, *noisy = [r for (m, *_), r in zip(jobs, got) if m == n]
        end = lambda r: (type(r["agent"]), any(w in str(o) for o in r["outputs"] for w in ("handoff was interrupted", "internal error", "handoff did not")))  # noqa: E731
        out[n] = not end(quiet)[1] and all(end(r) == end(quiet) for r in noisy)
    return out


if __name__ == "__main__":
    said, real = verdicts(), asyncio.run(truth())
    wrong = [n for n in real if (said.get(n, "-") in ("ok", "-")) != real[n]]
    for n, fine in real.items():
        print("XX" if n in wrong else "  ", n.ljust(26), said.get(n, "-").ljust(10), "survives" if fine else "LOST")
    print(f"{len(real) - len(wrong)} of {len(real)} agree. Missed: {[n for n in wrong if not real[n]]}. Over-cautious: {[n for n in wrong if real[n]]}")
