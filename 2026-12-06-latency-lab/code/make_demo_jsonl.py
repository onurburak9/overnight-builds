"""Write synthetic turn logs so analyze_jsonl.py can be tried without a live agent.

    python make_demo_jsonl.py demo.jsonl && python analyze_jsonl.py demo.jsonl

The numbers are made up (log-normal stages, ~40% of turns with a preemptive head start).
They exercise the real LatencyTracker against real livekit-agents ChatMessage objects, so
the file has exactly the shape a production run writes.
"""
import logging
import math
import random
import sys

from livekit.agents import llm

from turn_latency import Budget, LatencyTracker

# (model name, median LLM TTFT in seconds): assumptions, not measurements.
MODELS = [("gpt-4.1-mini", 0.32), ("gpt-4.1", 0.55)]


def main(path: str, turns_per_model: int = 200, seed: int = 7) -> None:
    logging.getLogger("turn_latency").setLevel(logging.ERROR)
    random.seed(seed)
    open(path, "w").close()
    t = LatencyTracker(Budget(e2e=1.0), jsonl_path=path)
    for model, median_ttft in MODELS:
        for _ in range(turns_per_model):
            eot = random.lognormvariate(-0.9, 0.25)
            ttft = random.lognormvariate(math.log(median_ttft), 0.45)
            tts = random.lognormvariate(-1.9, 0.3)
            head_start = min(0.3, eot * 0.6) if random.random() < 0.4 else 0.0
            e2e = max(eot, 0.25) + ttft + tts - head_start
            u = llm.ChatMessage(role="user", content=["q"],
                                metrics={"end_of_turn_delay": eot, "transcription_delay": 0.25})
            a = llm.ChatMessage(role="assistant", content=["a"], metrics={
                "llm_node_ttft": ttft, "tts_node_ttfb": tts, "e2e_latency": e2e,
                "llm_metadata": {"model_provider": "openai", "model_name": model}})
            t.add_turn(u, a)
    print(f"wrote {len(t.reports)} turns to {path}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "demo.jsonl")
