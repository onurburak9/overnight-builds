import json

from livekit.agents import llm

import analyze_jsonl as A
from turn_latency import Budget, LatencyTracker


def _turn(e2e, ttft, model):
    u = llm.ChatMessage(role="user", content=["q"], metrics={"end_of_turn_delay": 0.4, "transcription_delay": 0.2})
    a = llm.ChatMessage(role="assistant", content=["a"], metrics={
        "llm_node_ttft": ttft, "tts_node_ttfb": 0.1, "e2e_latency": e2e,
        "llm_metadata": {"model_provider": "openai", "model_name": model}})
    return u, a


def test_end_to_end_from_tracker_jsonl(tmp_path, capsys):
    p = tmp_path / "lat.jsonl"
    t = LatencyTracker(Budget(e2e=1.0), jsonl_path=str(p))
    for e2e, ttft in [(0.8, 0.3), (0.9, 0.3), (1.6, 1.0)]:
        t.add_turn(*_turn(e2e, ttft, "slow-model"))
    for e2e in (0.6, 0.7):
        t.add_turn(*_turn(e2e, 0.2, "fast-model"))
    with open(p, "a") as f:
        f.write("not json\n\n")
    groups = A.summarize(A.load([str(p)]), budget=1.0)
    assert [g["group"] for g in groups] == ["openai/slow-model", "openai/fast-model"]
    slow = groups[0]
    assert slow["turns"] == 3 and slow["over_pct"] == 33.3 and slow["blame"] == "llm_ttft"
    assert abs(slow["p50"] - 0.9) < 1e-9
    assert A.main([str(p), "--by", "combo"]) == 0
    out = capsys.readouterr().out
    assert "? + openai/slow-model + ?" in out and "p95" in out


def test_preemptive_savings_and_quiet_warning(tmp_path, caplog):
    import logging
    p = tmp_path / "lat.jsonl"
    t = LatencyTracker(Budget(e2e=1.0), jsonl_path=str(p))
    # stage sum = max(0.4, 0.2) + ttft + 0.1; e2e below that means preemptive overlap
    with caplog.at_level(logging.INFO, logger="turn_latency"):
        t.add_turn(*_turn(0.6, 0.4, "m"))   # sum 0.9 -> overlap 0.3
        t.add_turn(*_turn(0.8, 0.3, "m"))   # sum 0.8 -> overlap 0.0
        t.add_turn(*_turn(1.5, 1.0, "m"))   # sum 1.5 -> over budget, no overlap
    warns = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    # turn 1 breaches only the llm_ttft stage budget (0.4 > 0.35) but meets e2e: INFO, not WARNING.
    # turn 3 breaches e2e: the one WARNING.
    assert len(warns) == 1 and "e2e 1500 ms" in warns[0]
    infos = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert any("turn 1 over budget (llm_ttft)" in m for m in infos)
    assert all("{" not in w for w in warns)  # full JSON goes to DEBUG, not WARNING
    g = A.summarize(A.load([str(p)]))[0]
    assert g["preemptive_hit_pct"] == 33.3
    assert abs(g["preemptive_saved_p50"] - 0.3) < 1e-6
    assert "preemptive saved a median 300 ms on 33.3% of turns" in A.render([g], 1.0)
