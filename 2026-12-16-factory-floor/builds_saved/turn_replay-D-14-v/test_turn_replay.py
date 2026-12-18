import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0.2, "type": "vad", "speaking": True},
    {"t": 1.0, "type": "stt", "text": "What time", "final": False},
    "{oops",
    {"t": 1.2, "type": "vad", "speaking": False},
    {"t": 1.25, "type": "stt", "text": "What time is it?", "final": True},
    {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
    {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
    {"t": 2.112, "type": "agent_audio", "playing": True},
    {"t": 4.4, "type": "vad", "speaking": True},
    {"t": 4.6, "type": "stt", "text": "ok", "final": True},
    {"t": 4.8, "type": "vad", "speaking": False},
    {"t": 4.9, "type": "agent_audio", "playing": False},
    {"t": 7.0, "type": "end"},
)

EXPECTED = """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""

def test_example():
    r = replay(EXAMPLE)
    assert report(r) == EXPECTED
    assert r["interrupts"] == [{"at": 4.7, "turn": 1}]
    assert r["end"] == 7.0
    t1 = r["turns"][0]
    assert t1["user_end"] == 1.2 and t1["first_audio"] == 2.112 and t1["tools"] == ["clock"]

def test_silences():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 10, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 4.0
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.5, "type": "stt", "text": "hello", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 3.0, "type": "stt", "text": "there.", "final": True},
                 {"t": 10, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 2.2

def test_resume_and_late_stt():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.1, "type": "stt", "text": "Hi", "final": True},
                 {"t": 1.5, "type": "vad", "speaking": True},
                 {"t": 2, "type": "stt", "text": "there!", "final": True},
                 {"t": 2.0, "type": "vad", "speaking": False},
                 {"t": 5, "type": "end"}))
    assert len(r["turns"]) == 1
    assert r["turns"][0]["text"] == "Hi there!" and r["turns"][0]["reply_at"] == 2.5

def test_unfired_deadline():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False}))
    assert r["turns"][0]["reply_at"] is None and r["end"] is None

def test_errors():
    lines = ["", "# c", "[1]", '{"t": "x", "type": "vad"}', '{"t": 1, "type": "zz"}',
             '{"t": 1, "type": "vad"}', '{"t": 2, "type": "config", "foo": 1}',
             '{"t": 2, "type": "config", "min_silence": 5}',
             '{"t": 2, "type": "tool", "name": "a", "phase": "end"}',
             '{"t": 2, "type": "tool", "name": "a", "phase": "mid"}',
             '{"t": 2, "type": "tool", "name": "a", "phase": "start"}',
             '{"t": 2, "type": "tool", "name": "a", "phase": "start"}',
             '{"t": 1, "type": "vad", "speaking": true}',
             '{"t": 3, "type": "end"}', '{"t": 4, "type": "vad", "speaking": true}',
             None, '{"t": true, "type": "end"}', '{"t": NaN, "type": "end"}']
    r = replay(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
                           (7, "bad_config"), (8, "bad_config"), (9, "stray_tool"),
                           (10, "bad_tool"), (12, "bad_tool"), (13, "out_of_order"),
                           (15, "after_end"), (16, "bad_json"), (17, "bad_t"), (18, "bad_t")]
    report(r)

def test_config_and_real_interrupt():
    r = replay(L({"t": 0, "type": "config", "min_silence": 0.2},
                 {"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.4, "type": "stt", "text": "Hey.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.5, "type": "agent_audio", "playing": True},
                 {"t": 2, "type": "vad", "speaking": True},
                 {"t": 2.1, "type": "stt", "text": "wait no", "final": False},
                 {"t": 2.15, "type": "vad", "speaking": False},
                 {"t": 9, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 1.2
    assert r["interrupts"] == [{"at": 2.1, "turn": 1}]

def test_backchannel_short_no_interrupt():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 4.5, "type": "agent_audio", "playing": True},
                 {"t": 5, "type": "vad", "speaking": True},
                 {"t": 5.1, "type": "stt", "text": "Yeah, ok.", "final": True},
                 {"t": 5.2, "type": "vad", "speaking": False}))
    assert r["interrupts"] == [] and r["turns"][0]["latency"] == 3.5

def test_garbage_never_crashes():
    for x in [None, 5, "abc", ["{}", 3, b"x", '{"t":1e999,"type":"end"}', "[" * 5000]]:
        replay(x)
    report({}); report(None); report({"turns": [{"n": 1, "latency": "x"}], "errors": [1]})


def _dotted_ok_log(text):
    return [
        '{"t":0,"type":"vad","speaking":true}',
        '{"t":1,"type":"vad","speaking":false}',
        '{"t":1.0,"type":"stt","text":"Hi.","final":true}',
        '{"t":1.6,"type":"agent_audio","playing":true}',
        '{"t":2.0,"type":"vad","speaking":true}',
        '{"t":2.1,"type":"stt","text":"%s","final":true}' % text,
        '{"t":2.2,"type":"vad","speaking":false}',
        '{"t":5,"type":"end"}',
    ]


def test_dotted_ok_is_backchannel_not_interrupt():
    from turn_replay import replay
    assert replay(_dotted_ok_log("ok"))["interrupts"] == []
    assert replay(_dotted_ok_log("O.K."))["interrupts"] == []
    assert replay(_dotted_ok_log("stop"))["interrupts"] == [{"at": 2.1, "turn": 1}]
