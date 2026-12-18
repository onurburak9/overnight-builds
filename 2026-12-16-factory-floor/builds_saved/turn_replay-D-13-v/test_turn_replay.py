import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.0, "type": "vad", "speaking": True},
    {"t": 0.9, "type": "stt", "text": "What time", "final": False},
    "{oops",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 2.5, "type": "vad", "speaking": True},
    {"t": 3.0, "type": "vad", "speaking": False},
    {"t": 3.0, "type": "agent_audio", "playing": False},
    {"t": 3.1, "type": "stt", "text": "ok", "final": False},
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
  line 3: bad_json
"""
    assert r["interrupts"] == [{"at": 2.5, "turn": 1}]
    assert r["end"] == 7.0

def test_slow_and_errors():
    r = replay(L("", "# c", {"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "so um", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 0.5, "type": "vad", "speaking": True},
                 {"t": "x", "type": "vad"}, {"t": 1, "type": "zz"},
                 {"t": 1, "type": "vad"}, {"t": 1, "type": "config", "max_wait": -1},
                 {"t": 1, "type": "tool", "name": "x", "phase": "end"},
                 {"t": 1, "type": "tool", "name": "x", "phase": "mid"},
                 {"t": 9, "type": "end"}, {"t": 10, "type": "end"}, [1, 2], None))
    assert r["turns"][0]["reply_at"] == 2.2
    assert [c for _, c in r["errors"]] == ["out_of_order", "bad_t", "bad_type", "bad_field",
        "bad_config", "stray_tool", "bad_tool", "after_end", "bad_json", "bad_json"]

def test_backchannel_short_no_interrupt():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 3, "type": "vad", "speaking": True},
                 {"t": 3.1, "type": "vad", "speaking": False},
                 {"t": 3.2, "type": "stt", "text": "yeah", "final": True},
                 {"t": 5, "type": "vad", "speaking": True},
                 {"t": 5.1, "type": "vad", "speaking": False},
                 {"t": 5.2, "type": "stt", "text": "wait stop", "final": True}))
    assert r["interrupts"] == [{"at": 5, "turn": 1}]
    assert r["turns"][0]["reply_at"] == 1.5 and r["turns"][0]["latency"] == 1.0
    report(r)

def test_garbage():
    report(replay(["\x00", "1", '{"t":1e999,"type":"end"}', '{"t":true,"type":"end"}']))
    report(replay([]))
