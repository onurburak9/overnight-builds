import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.0, "type": "vad", "speaking": True},
    {"t": 0.8, "type": "stt", "text": "What time", "final": False},
    "{not json",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 3.0, "type": "vad", "speaking": True},
    {"t": 3.5, "type": "agent_audio", "playing": False},
    {"t": 3.6, "type": "stt", "text": "ok", "final": True},
    {"t": 4.8, "type": "vad", "speaking": False},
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
    assert r["interrupts"] == [{"at": 3.3, "turn": 1}]
    assert r["end"] == 7.0

def test_finished_and_partial():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "hello there", "final": False},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 10, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 4.0

def test_real_words_interrupt():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 3, "type": "vad", "speaking": True},
                 {"t": 3.1, "type": "stt", "text": "wait stop", "final": False},
                 {"t": 3.2, "type": "vad", "speaking": False}))
    assert r["interrupts"] == [{"at": 3.1, "turn": 1}]
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "agent_audio", "playing": True},
                 {"t": 3, "type": "vad", "speaking": True},
                 {"t": 3.1, "type": "stt", "text": "Yeah.", "final": True},
                 {"t": 3.2, "type": "vad", "speaking": False}))
    assert r["interrupts"] == []

def test_errors():
    r = replay(L("", "# c", {"t": "x", "type": "vad"}, {"t": 1, "type": "zz"},
                 {"t": 1, "type": "vad"}, {"t": 2, "type": "config", "foo": 1},
                 {"t": 2, "type": "config", "max_wait": -1},
                 {"t": 3, "type": "tool", "name": "a", "phase": "end"},
                 {"t": 3, "type": "tool", "phase": "start"},
                 {"t": 2.5, "type": "end"}, {"t": 4, "type": "end"}, {"t": 5, "type": "vad", "speaking": True},
                 [1], None))
    assert [c for _, c in r["errors"]] == ["bad_t", "bad_type", "bad_field", "bad_config",
        "bad_config", "stray_tool", "bad_tool", "out_of_order", "after_end", "bad_json", "bad_json"]
    assert r["errors"][0][0] == 3

def test_config_override():
    r = replay(L({"t": 0, "type": "config", "min_silence": 0.2},
                 {"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False}, {"t": 5, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 1.2

def test_never_crash():
    for junk in (["null"], ["1"], ['{"t": NaN, "type": "end"}'], [123], ["[]"], ['{"t":1e999}']):
        replay(junk)
    print(report(replay([])))
