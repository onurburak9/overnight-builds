"""OTel tests: views drop per-call attributes, buckets resolve voice latencies, live sink records."""
from livekit.agents import llm
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from otel_latency import VOICE_BUCKETS, LiveTurnMetrics, setup_meter_provider
from turn_latency import Budget, LatencyTracker


def _points(reader):
    out = {}
    for rm in reader.get_metrics_data().resource_metrics:
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                out[m.name] = list(m.data.data_points)
    return out


def _turn(e2e, ttft=0.3):
    u = llm.ChatMessage(role="user", content=["hi"], metrics={"end_of_turn_delay": 0.4,
                                                              "transcription_delay": 0.2})
    a = llm.ChatMessage(role="assistant", content=["yo"], metrics={
        "llm_node_ttft": ttft, "tts_node_ttfb": 0.12, "e2e_latency": e2e,
        "llm_metadata": {"model_provider": "openai", "model_name": "gpt-4.1-mini"}})
    return u, a


def test_live_sink_records_each_turn_with_voice_buckets():
    reader = InMemoryMetricReader()
    mp = setup_meter_provider(reader=reader, set_global=False)
    t = LatencyTracker(Budget(e2e=1.0), sink=LiveTurnMetrics(service="demo", meter_provider=mp))
    for e2e in (0.7, 0.85, 1.3):
        t.add_turn(*_turn(e2e, ttft=0.9 if e2e > 1 else 0.3))
    pts = _points(reader)
    e2e = pts["voice.turn.e2e_latency"]
    assert len(e2e) == 1  # one series, not one per call
    p = e2e[0]
    assert p.count == 3
    assert tuple(p.explicit_bounds) == VOICE_BUCKETS
    assert dict(p.attributes) == {"interrupted": False, "service": "demo",
                                  "model_provider": "openai", "model_name": "gpt-4.1-mini"}
    # 0.7 and 0.85 fall in different buckets: buckets actually resolve the voice range
    assert sum(1 for c in p.bucket_counts if c) == 3
    over = pts["voice.turn.over_budget"][0]
    assert over.value == 1 and over.attributes["worst_stage"] == "llm_ttft"


def test_view_strips_job_attributes_from_livekit_histograms():
    reader = InMemoryMetricReader()
    mp = setup_meter_provider(reader=reader, set_global=False)
    h = mp.get_meter("livekit-agents").create_histogram("lk.agents.turn.e2e_latency", unit="s")
    for room in ("RM_a", "RM_b", "RM_c"):
        h.record(0.9, attributes={"room_id": room, "job_id": "AJ_" + room,
                                  "model_provider": "openai", "model_name": "gpt-4.1-mini"})
    pts = _points(reader)["lk.agents.turn.e2e_latency"]
    assert len(pts) == 1 and pts[0].count == 3
    assert "room_id" not in pts[0].attributes
