import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example_report():
    lines = L(
        {"t": 0.2, "type": "vad", "speaking": True},
        {"t": 1.0, "type": "stt", "text": "What time", "final": False},
        "{not json",
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 1.3, "type": "stt", "text": "What time is it?", "final": True},
        {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
        {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
        {"t": 2.112, "type": "agent_audio", "playing": True},
        {"t": 2.5, "type": "vad", "speaking": True},
        {"t": 2.6, "type": "stt", "text": "ok", "final": False},
        {"t": 2.9, "type": "agent_audio", "playing": False},
        {"t": 3.0, "type": "vad", "speaking": False},
        {"t": 3.1, "type": "stt", "text": "ok", "final": False},
        {"t": 7.0, "type": "end"},
    )
    r = replay(lines)
    assert r["end"] == 7.0
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}]
    print(report(r))
    assert report(r) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json"""

def test_errors():
    lines = ["", "# c", "[1]", '{"t":"x","type":"vad"}', '{"t":1,"type":"foo"}',
             '{"t":1,"type":"vad"}', '{"t":2,"type":"config","max_wait":-1}',
             '{"t":2,"type":"tool","name":"a","phase":"end"}',
             '{"t":2,"type":"tool","name":"a","phase":"start"}',
             '{"t":2,"type":"tool","name":"a","phase":"start"}',
             '{"t":1,"type":"vad","speaking":true}',
             '{"t":3,"type":"end"}', '{"t":4,"type":"vad","speaking":true}', 5]
    r = replay(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
        (7, "bad_config"), (8, "stray_tool"), (10, "bad_tool"), (11, "out_of_order"),
        (13, "after_end"), (14, "bad_json")]
    assert r["turns"] == [] and r["end"] == 3

def test_slow_and_partial_and_real_interrupt():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 1, "type": "stt", "text": "so I was", "final": True},
        {"t": 1, "type": "vad", "speaking": False},
        {"t": 1.5, "type": "vad", "speaking": True},
        {"t": 2, "type": "vad", "speaking": False},
        {"t": 2.1, "type": "stt", "text": "thinking.", "final": True},
        {"t": 3, "type": "agent_audio", "playing": True},
        {"t": 3.1, "type": "vad", "speaking": True},
        {"t": 3.2, "type": "stt", "text": "wait stop", "final": False},
        {"t": 3.25, "type": "vad", "speaking": False},
    ))
    t1 = r["turns"][0]
    assert t1["text"] == "so I was thinking." and t1["reply_at"] == 2.5 and t1["latency"] == 1.0
    assert r["interrupts"] == [{"at": 3.2, "turn": 1}]
    assert r["turns"][1]["reply_at"] == 6.25 and r["end"] is None

def test_backchannel_ignored():
    r = replay(L(
        {"t": 0, "type": "agent_audio", "playing": True},
        {"t": 1, "type": "vad", "speaking": True},
        {"t": 1.1, "type": "stt", "text": "yeah", "final": True},
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 9, "type": "end"},
    ))
    assert r["turns"] == [] and r["interrupts"] == []
    assert "p50: -" in report(r)

# --- fixer regression tests (REVIEW.md findings 1-3) ---

def test_huge_int_does_not_crash():
    r = replay(['{"t": ' + '9'*400 + ', "type": "end"}',
                '{"t": 1, "type": "config", "max_wait": ' + '9'*400 + '}'])
    assert r["errors"] == [(1, "bad_t"), (2, "bad_config")]

def test_late_real_transcript_counts_interrupt():
    r = replay(L(
        {"t": 0, "type": "agent_audio", "playing": True},
        {"t": 1.0, "type": "vad", "speaking": True},
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 1.4, "type": "stt", "text": "cancel my order", "final": True},
        {"t": 3, "type": "agent_audio", "playing": False},
        {"t": 5, "type": "vad", "speaking": True},
        {"t": 5.5, "type": "stt", "text": "What time is it?", "final": True},
        {"t": 6, "type": "vad", "speaking": False},
        {"t": 7, "type": "end"},
    ))
    assert r["interrupts"] == [{"at": 1.4, "turn": None}]
    assert [t["text"] for t in r["turns"]] == ["cancel my order", "What time is it?"]

def test_late_backchannel_still_ignored():
    r = replay(L(
        {"t": 0, "type": "agent_audio", "playing": True},
        {"t": 1, "type": "vad", "speaking": True},
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 1.4, "type": "stt", "text": "yeah", "final": True},
        {"t": 9, "type": "end"},
    ))
    assert r["turns"] == [] and r["interrupts"] == []

def test_latency_equals_returned_difference():
    r = replay(L(
        {"t": 0, "type": "vad", "speaking": True},
        {"t": 0.1, "type": "stt", "text": "Hi.", "final": True},
        {"t": 1.0000004, "type": "vad", "speaking": False},
        {"t": 1.5000006, "type": "agent_audio", "playing": True},
        {"t": 2, "type": "end"},
    ))
    t = r["turns"][0]
    assert t["latency"] == round(t["first_audio"] - t["user_end"], 6) == 0.500001
