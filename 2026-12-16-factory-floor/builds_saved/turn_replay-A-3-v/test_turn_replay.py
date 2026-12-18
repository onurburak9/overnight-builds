import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.0, "type": "vad", "speaking": True},
    {"t": 1.0, "type": "stt", "text": "What time", "final": False},
    "{not json",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 2.5, "type": "vad", "speaking": True},
    {"t": 3.0, "type": "vad", "speaking": False},
    {"t": 3.1, "type": "stt", "text": "ok", "final": False},
    {"t": 3.5, "type": "agent_audio", "playing": False},
    {"t": 7.0, "type": "end"},
)

def test_example_report():
    r = replay(EXAMPLE)
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}]
    assert r["end"] == 7.0

def test_slow_and_resume():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1.1, "type": "stt", "text": "I want", "final": True},
        {"t": 1.5, "type": "vad", "speaking": True},
        {"t": 2, "type": "vad", "speaking": False},
        {"t": 2.1, "type": "stt", "text": "pizza", "final": True},
    ))
    t = r["turns"]
    assert len(t) == 1 and t[0]["text"] == "I want pizza"
    assert t[0]["reply_at"] == 3.2 and t[0]["user_end"] == 2

def test_errors():
    r = replay(L(
        "", "# c", "[1]", {"type": "vad"}, {"t": "x", "type": "vad"},
        {"t": 1, "type": "nope"}, {"t": 2, "type": "vad", "speaking": 1},
        {"t": 2, "type": "config", "max_wait": -1},
        {"t": 2, "type": "config", "foo": 1},
        {"t": 2, "type": "tool", "name": "a", "phase": "end"},
        {"t": 2, "type": "tool", "name": "a", "phase": "go"},
        {"t": 2, "type": "tool", "name": "a", "phase": "start"},
        {"t": 2, "type": "tool", "name": "a", "phase": "start"},
        {"t": 1, "type": "end"},
        {"t": 3, "type": "end"},
        {"t": 4, "type": "end"},
        "garbage", None, 5,
    ))
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_t"),
        (6, "bad_type"), (7, "bad_field"), (8, "bad_config"), (9, "bad_config"),
        (10, "stray_tool"), (11, "bad_tool"), (13, "bad_tool"),
        (14, "out_of_order"), (16, "after_end"), (17, "after_end"),
        (18, "after_end"), (19, "after_end")]
    assert r["end"] == 3

def test_backchannel_no_interrupt_and_real_text():
    base = [
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1.1, "type": "stt", "text": "Hi.", "final": True},
        {"t": 2, "type": "agent_audio", "playing": True},
        {"t": 3, "type": "vad", "speaking": True},
        {"t": 3.1, "type": "vad", "speaking": False},
    ]
    r = replay(L(*base, {"t": 3.2, "type": "stt", "text": "Yeah.", "final": True}))
    assert r["interrupts"] == []
    r = replay(L(*base, {"t": 3.2, "type": "stt", "text": "wait stop", "final": True}))
    assert r["interrupts"] == [{"at": 3.2, "turn": 1}]
    assert r["turns"][0]["interrupted"]

def test_config_and_garbage_input():
    r = replay(L({"t": 0, "type": "config", "min_silence": 0.1},
                 {"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1, "type": "stt", "text": "Go!", "final": True}))
    assert r["turns"][0]["reply_at"] == 1.1
    assert replay([])["turns"] == []
    report(replay(["{}", "nan", '{"t": NaN, "type":"end"}']))
