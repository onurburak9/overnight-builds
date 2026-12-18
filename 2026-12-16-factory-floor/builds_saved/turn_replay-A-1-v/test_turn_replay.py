import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def example():
    return L(
        {"t": 0.2, "type": "vad", "speaking": True},
        {"t": 1.0, "type": "stt", "text": "What time is", "final": False},
        "{not json",
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
        {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
        {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
        {"t": 2.112, "type": "agent_audio", "playing": True},
        {"t": 2.5, "type": "vad", "speaking": True},
        {"t": 2.9, "type": "vad", "speaking": False},
        {"t": 3.0, "type": "stt", "text": "ok", "final": False},
        {"t": 3.1, "type": "agent_audio", "playing": False},
        {"t": 6.5, "type": "end"},
    )

def test_example_report():
    r = replay(example())
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     5.900        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}]
    assert r["end"] == 6.5

def test_slow_and_partial_and_resume():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "stt", "text": "I want", "final": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 2, "type": "vad", "speaking": True},   # resumes before 2.2
        {"t": 3, "type": "vad", "speaking": False},
        {"t": 3, "type": "stt", "text": "pizza", "final": False},
        {"t": 4, "type": "stt", "text": "pizza.", "final": True},  # deadline already past 3.5 -> 4
    ))
    t = r["turns"]
    assert len(t) == 1 and t[0]["reply_at"] == 4.0 and t[0]["user_end"] == 3.0
    assert t[0]["text"] == "I want pizza."

def test_partial_max_wait():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False}), max_wait=2)
    assert r["turns"][0]["reply_at"] == 3.0

def test_real_words_interrupt():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 3, "type": "vad", "speaking": True},
                 {"t": 3.1, "type": "vad", "speaking": False},
                 {"t": 3.2, "type": "stt", "text": "stop", "final": True},
                 {"t": 3.3, "type": "stt", "text": "yeah", "final": True}))
    assert r["interrupts"] == [{"at": 3.2, "turn": 1}]

def test_errors():
    r = replay(["", "# c", "[]", '{"t":"x","type":"vad"}', '{"t":1,"type":"zz"}',
                '{"t":2,"type":"vad"}', '{"t":2,"type":"vad","speaking":false}', '{"t":1,"type":"vad","speaking":true}',
                '{"t":3,"type":"config","max_wait":-1}', '{"t":3,"type":"tool","name":"a","phase":"end"}',
                '{"t":3,"type":"tool","name":"","phase":"start"}', '{"t":4,"type":"end"}',
                '{"t":5,"type":"vad","speaking":true}', None, 5])
    assert [c for _, c in r["errors"]] == ["bad_json", "bad_t", "bad_type", "bad_field", "out_of_order",
        "bad_config", "stray_tool", "bad_tool", "after_end", "after_end", "after_end"]
    assert r["errors"][0] == (3, "bad_json")
    report(r)

def test_empty():
    r = replay([])
    assert r == {"turns": [], "interrupts": [], "errors": [], "end": None}
    assert "latency p50: -" in report(r)
