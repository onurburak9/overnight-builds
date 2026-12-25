"""The cancelled handoff with an interruption detector in place of plain voice activity.

LiveKit's adaptive detector is a hosted model, so it can't run here. LiveKit accepts any detector object, so this puts a stand-in
in the same slot whose answer is fixed: every overlap is a real interruption, or every overlap is just listening noise.
That shows what the session does with each answer, not how often the hosted model gives it.

    python handoff_adaptive.py [real]
"""
import asyncio, json, logging, sys, time
from concurrent.futures import ProcessPoolExecutor

from livekit.agents import inference
from livekit.agents.inference import interruption as ix

from blindspots import pipeline, run
from blindspots.run import run_call, timeline
from handoff_with_audio import DONE, WAYS, desk

NO_EDGE = "listening noise, boundary off"  # backchannel_boundary (0, 1): no first second in which voice activity decides alone
VERDICTS = ("vad", "interruption", "listening noise", NO_EDGE)
SPEAKS = (0.1, 0.5, 0.9, 1.3, 2.0, 2.7, 3.4)
SEEN: list = []
SESSION = run.AgentSession


class Stream:
    """Answers 0.2 s after the overlap starts, as fast as the hosted one could."""

    def __init__(self, yes: bool) -> None:
        self.yes, self.q, self.start = yes, asyncio.Queue(), None

    def push_frame(self, f) -> None:
        if isinstance(f, ix.OverlapSpeechStartedEvent):
            self.start = f.started_at
            if self.yes:
                asyncio.get_running_loop().call_later(0.2, self.say, True, False)
        elif isinstance(f, ix.OverlapSpeechEndedEvent) and self.start is not None:
            self.say(False, f.agent_ended)

    def say(self, yes: bool, agent_ended: bool) -> None:
        if self.start is not None:
            SEEN.append("interruption" if yes else "agent ended first" if agent_ended else "listening noise")
            self.q.put_nowait(inference.OverlappingSpeechEvent(created_at=time.time(), detected_at=time.time(), is_interruption=yes, agent_ended=agent_ended, overlap_started_at=self.start))
            self.start = None

    def flush(self) -> None: ...
    def end_input(self) -> None: ...
    async def aclose(self) -> None: ...
    def __aiter__(self): return self
    async def __anext__(self): return await self.q.get()


class Fixed(inference.InterruptionDetector):
    model, provider = "fixed answer", "test"

    def __init__(self, yes: bool) -> None:
        super().__init__()
        self.yes = yes

    def stream(self, **kw) -> Stream:
        return Stream(self.yes)


def with_detector(cls, verdict: str):
    if verdict == "vad":
        return cls

    class D(cls):
        def __init__(self, backend, phone) -> None:
            super().__init__(backend, phone)
            self._interruption_detection = Fixed(verdict == "interruption")  # what Agent(turn_handling={"interruption": {"mode": detector}}) sets
    return D


def one(a) -> dict:
    logging.disable(logging.CRITICAL)
    verdict, way, after, real = a
    DONE.clear(); SEEN.clear(); run.AgentSession = SESSION
    if verdict == NO_EDGE:
        def session(**kw):
            kw["turn_handling"]["interruption"]["backchannel_boundary"] = (0.0, 1.0)
            return SESSION(**kw)
        run.AgentSession = session
    rules = [{"hear": "Sure", "say": "Okay, thanks.", "during": True, "delay": after, "once": True},
             {"hear": "Front desk", "say": "I have a question about my bill.", "once": True}, {"hear": "Billing, how", "say": "Goodbye.", "once": True, "then_hangup": True}]
    r = run_call({"rules": rules, "limit": 20.0}, mods={"Agent": with_detector(desk(way, 0.5), verdict), "pipeline": pipeline}, real_time=real)
    ev = {k: [e["t"] for e in r["events"] if e["kind"] == k] for k in ("agent_start", "caller_start")}
    return dict(verdict=verdict, way=way, speaks=after, handed_over="billing" in DONE, asked=list(SEEN),
                output=[h["text"] for h in r["history"] if h["type"] == "output"], lines=[f"{t:.1f} {w}: {x}" for t, w, x in timeline(r)], ev=ev)


if __name__ == "__main__":
    real = "real" in sys.argv
    jobs = [(v, w, s, real) for v in VERDICTS for w in WAYS[:2] for s in SPEAKS]
    with ProcessPoolExecutor(len(jobs) // 2 if real else 4) as ex:
        out = list(ex.map(one, jobs))
    json.dump(out, open("handoff_adaptive_real.json" if real else "handoff_adaptive.json", "w"), indent=1)
    for v in VERDICTS:
        for w in WAYS[:2]:
            print(f"{v:16} {w:24}", *(f"{o['speaks']}:{'moved' if o['handed_over'] else 'STUCK'}({len(o['asked'])})" for o in out if (o["verdict"], o["way"]) == (v, w)))
    o = next(o for o in out if o["verdict"] == "listening noise" and o["speaks"] == 2.0); print(*o["lines"], o["asked"], o["ev"], sep="\n")
