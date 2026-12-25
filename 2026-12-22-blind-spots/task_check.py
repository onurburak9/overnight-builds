"""python task_check.py: LiveKit's ready-made tasks under a remark. Real time, about 12 s. Writes task_check.json.
A tool spends 3 s on a look-up, then awaits GetEmailTask, GetNameTask or a TaskGroup; the caller says "Okay, thanks." at three moments."""
import asyncio, json
from livekit.agents import Agent, RunContext, function_tool
from livekit.agents.beta.workflows import GetEmailTask, TaskGroup
from livekit.agents.beta.workflows.name import GetNameTask
from handoff_check import run_all


def group():
    g = TaskGroup()
    g.add(lambda: GetEmailTask(), id="email", description="the caller's email")
    return g


TASKS = {"GetEmailTask": GetEmailTask, "GetNameTask": GetNameTask, "TaskGroup": group}


def desk(make, lookup: float, fix: bool):
    class Desk(Agent):
        def __init__(self): super().__init__(instructions="desk")

        @function_tool
        async def collect(self, ctx: RunContext) -> str:
            """Collect a detail."""
            if fix: ctx.disallow_interruptions()
            await asyncio.sleep(lookup)
            return str(await make())
    return Desk


if __name__ == "__main__":
    out = []
    for name, make in TASKS.items():
        for lookup, fix in ((0.0, False), (3.0, False), (3.0, True)):
            for r in run_all(desk(make, lookup, fix), "collect", says="Sure, let me look that up, and then I need one more detail from you. ", wait=6.0):
                out.append(dict(task=name, lookup=lookup, fix=fix, at=r["at"], ends_in=type(r["agent"]).__name__, outputs=r["outputs"], heard=r["heard"]))
                print(out[-1])
    json.dump(out, open("task_check.json", "w"), indent=1)
