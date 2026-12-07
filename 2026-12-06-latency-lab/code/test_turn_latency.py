"""Tests against real livekit-agents objects (ChatMessage, ConversationItemAddedEvent)."""
from livekit.agents import llm
from livekit.agents.voice.events import ConversationItemAddedEvent
from livekit.rtc import EventEmitter

from turn_latency import Budget, LatencyTracker, format_summary, percentile


def _user(text, **m):
    return llm.ChatMessage(role="user", content=[text], metrics=m)


def _asst(text, **m):
    return llm.ChatMessage(role="assistant", content=[text], metrics=m)


class FakeSession(EventEmitter):
    pass


def test_pairs_user_and_assistant_via_session_event():
    s = FakeSession()
    t = LatencyTracker(Budget(e2e=1.0)).attach(s)
    s.emit("conversation_item_added", ConversationItemAddedEvent(item=_user(
        "book me a table", stopped_speaking_at=100.0, end_of_turn_delay=0.42,
        transcription_delay=0.30, on_user_turn_completed_delay=0.01)))
    s.emit("conversation_item_added", ConversationItemAddedEvent(item=_asst(
        "sure, for how many?", started_speaking_at=100.95, llm_node_ttft=0.31,
        tts_node_ttfb=0.18, playback_latency=0.01, e2e_latency=0.95,
        llm_metadata={"model_provider": "openai", "model_name": "gpt-4.1-mini"})))
    assert len(t.reports) == 1
    r = t.reports[0]
    assert r.user_text == "book me a table"
    assert r.stages["endpointing"] == 0.42 and r.stages["llm_ttft"] == 0.31
    assert abs(r.critical_path - (0.42 + 0.01 + 0.31 + 0.18 + 0.01)) < 1e-9
    assert abs(r.overlap - (r.critical_path - 0.95)) < 1e-9
    assert r.breaches == []
    assert r.models == {"llm": "openai/gpt-4.1-mini"}


def test_breach_names_worst_stage():
    t = LatencyTracker(Budget())
    r = t.add_turn(_user("hi", end_of_turn_delay=0.5, transcription_delay=0.2),
                   _asst("hello", llm_node_ttft=1.2, tts_node_ttfb=0.15, e2e_latency=1.9))
    assert "e2e" in r.breaches and "llm_ttft" in r.breaches
    assert r.worst_stage == "llm_ttft"


def test_assistant_without_metrics_is_ignored():
    s = FakeSession()
    t = LatencyTracker().attach(s)
    s.emit("conversation_item_added", ConversationItemAddedEvent(item=_asst("greeting")))
    assert t.reports == []


def test_summary_percentiles_and_format():
    t = LatencyTracker(Budget(e2e=1.0))
    for e2e in [0.8, 0.9, 1.0, 1.1, 2.0]:
        t.add_turn(_user("x", end_of_turn_delay=0.4), _asst("y", llm_node_ttft=0.3, e2e_latency=e2e))
    s = t.summary()
    assert s["turns"] == 5
    assert s["e2e"]["p50"] == 1.0
    assert s["e2e"]["over_budget_pct"] == 40.0
    txt = format_summary(s)
    assert "e2e" in txt and "p95" in txt


def test_percentile_interpolates():
    assert percentile([1, 2, 3, 4], 50) == 2.5
    assert percentile([], 50) is None
