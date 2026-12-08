"""Minimal LiveKit agent with the latency tracker wired in (livekit-agents 1.9.x).

Run:  python agent_example.py dev   (needs LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET)
Model strings go through LiveKit Inference; swap for your own plugins as needed.
"""
import json
import logging

from livekit.agents import Agent, AgentServer, AgentSession, JobContext, cli

from turn_latency import Budget, LatencyTracker, format_summary

logging.basicConfig(level=logging.INFO)
server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    session = AgentSession(
        stt="deepgram/nova-3",
        llm="openai/gpt-4.1-mini",
        tts="cartesia/sonic-3",
        turn_handling={
            "endpointing": {"mode": "dynamic", "min_delay": 0.4, "max_delay": 2.5},
            "preemptive_generation": {"enabled": True},
        },
    )

    tracker = LatencyTracker(Budget(e2e=1.0), jsonl_path=f"latency-{ctx.room.name}.jsonl").attach(session)

    async def _report() -> None:
        s = tracker.summary()
        logging.getLogger("turn_latency").info("session summary\n%s\n%s",
                                               format_summary(s), json.dumps(s, default=str))

    ctx.add_shutdown_callback(_report)

    await session.start(agent=Agent(instructions="You are a concise, friendly voice assistant."),
                        room=ctx.room)


if __name__ == "__main__":
    cli.run_app(server)
