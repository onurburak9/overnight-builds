import json, pytest
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.0, "type": "vad", "speaking": True},
    {"t": 1.0, "type": "stt", "text": "What time", "final": False},
    "{bad",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 3.0, "type": "vad", "speaking": True},
    {"t": 3.5, "type": "agent_audio", "playing": False},
    {"t": 3.6, "type": "vad", "speaking": False},
    {"t": 4.0, "type": "stt", "text": "ok", "final": False},
    {"t": 9.0, "type": "end"},
)

def test_example_report():
    r = replay(EXAMPLE)
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.600        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""
    assert r["interrupts"] == [{"at": 3.0, "turn": 1}]
    assert r["end"] == 9.0

def test_slow_and_real_speech_interrupt():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1.1, "type": "stt", "text": "so I was thinking", "final": True},
        {"t": 2.5, "type": "agent_audio", "playing": True},
        {"t": 3.0, "type": "vad", "speaking": True},
        {"t": 3.1, "type": "vad", "speaking": False},
        {"t": 3.2, "type": "stt", "text": "wait stop", "final": True},
    ))
    assert r["turns"][0]["reply_at"] == 2.2
    assert r["interrupts"] == [{"at": 3.0, "turn": 1}]

def test_backchannel_short_no_interrupt():
    r = replay(L(
        {"t": 0, "type": "stt", "text": "Hi.", "final": True},
        {"t": 1, "type": "agent_audio", "playing": True},
        {"t": 2, "type": "vad", "speaking": True},
        {"t": 2.1, "type": "vad", "speaking": False},
        {"t": 2.2, "type": "stt", "text": "yeah", "final": True},
        {"t": 2.3, "type": "end"},
    ))
    assert r["interrupts"] == []
    assert len(r["turns"]) == 1

def test_errors():
    r = replay(L(
        "", "# c", "[1]", {"t": "x", "type": "vad"}, {"t": 1, "type": "nope"},
        {"t": 2, "type": "vad"}, {"t": 2, "type": "config", "max_wait": -1},
        {"t": 2, "type": "tool", "name": "a", "phase": "end"},
        {"t": 1, "type": "vad", "speaking": True},
        {"t": 3, "type": "end"}, {"t": 4, "type": "vad", "speaking": True},
    ))
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"),
        (6, "bad_field"), (7, "bad_config"), (8, "stray_tool"),
        (9, "out_of_order"), (11, "after_end")]
    report(r)

def test_config_and_garbage():
    r = replay(L({"t": 0, "type": "config", "min_silence": 0.1},
                 {"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Yes!", "final": True},
                 {"t": 1, "type": "vad", "speaking": False}) + [None, 5])
    assert r["turns"][0]["reply_at"] == 1.1
    assert report(replay([])).endswith("latency p50: -  p90: -  max: -")
