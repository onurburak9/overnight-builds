import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def example():
    return L(
        {"t": 0.0, "type": "vad", "speaking": True},
        {"t": 0.6, "type": "stt", "text": "What time", "final": False},
        "{not json",
        {"t": 1.2, "type": "stt", "text": "What time is it?", "final": True},
        {"t": 1.2, "type": "vad", "speaking": False},
        {"t": 1.75, "type": "tool", "name": "clock", "phase": "start"},
        {"t": 2.0, "type": "tool", "name": "clock", "phase": "end"},
        {"t": 2.112, "type": "agent_audio", "playing": True},
        {"t": 2.5, "type": "vad", "speaking": True},
        {"t": 2.9, "type": "agent_audio", "playing": False},
        {"t": 3.0, "type": "stt", "text": "ok", "final": True},
        {"t": 4.8, "type": "vad", "speaking": False},
        {"t": 7.0, "type": "end"},
    )

def test_example_report():
    r = replay(example())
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
    assert r["turns"][0]["tools"] == ["clock"]

def test_silences():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "hello there", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 3, "type": "vad", "speaking": True},
                 {"t": 3.5, "type": "stt", "text": "and", "final": False},
                 {"t": 4, "type": "vad", "speaking": False},
                 {"t": 9, "type": "end"}))
    assert [x["reply_at"] for x in r["turns"]] == [2.2, 7.0]

def test_errors_never_crash():
    lines = ["", "# c", "[1]", '{"t":"x","type":"vad"}', '{"t":1,"type":"zz"}',
             '{"t":2,"type":"vad"}', '{"t":2,"type":"vad","speaking":false}', '{"t":1,"type":"vad","speaking":true}',
             '{"t":3,"type":"config","max_wait":-1}',
             '{"t":3,"type":"tool","name":"a","phase":"end"}',
             '{"t":3,"type":"tool","name":"a","phase":"start"}',
             '{"t":4,"type":"end"}', '{"t":5,"type":"end"}', None, 5]
    r = replay(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"),
        (6, "bad_field"), (8, "out_of_order"), (9, "bad_config"),
        (10, "stray_tool"), (11, "stray_tool"), (13, "after_end"),
        (14, "after_end"), (15, "after_end")]
    report(r)

def test_bad_tool_and_config():
    r = replay(L({"t": 0, "type": "config", "min_silence": 0.2},
                 {"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.5, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 1.6, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 2, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 1.2
    assert r["errors"] == [(5, "bad_tool"), (6, "bad_tool")]


# ---- fixer regression tests ----
BIG = "1" + "0" * 400

def test_huge_ints_do_not_crash():
    r = replay(['{"t": %s, "type": "vad", "speaking": true}' % BIG,
                '{"t": 1, "type": "config", "max_wait": %s}' % BIG])
    assert r["errors"] == [(1, "bad_t"), (2, "bad_config")]

def test_final_after_vad_off_during_audio_interrupts():
    r = replay(L({"t": 0, "type": "agent_audio", "playing": True},
                 {"t": 0.1, "type": "vad", "speaking": True},
                 {"t": 0.25, "type": "vad", "speaking": False},
                 {"t": 0.4, "type": "stt", "text": "stop that", "final": True},
                 {"t": 5, "type": "end"}))
    assert r["interrupts"] == [{"at": 0.4, "turn": None}]

def test_backchannel_after_vad_off_no_interrupt():
    r = replay(L({"t": 0, "type": "agent_audio", "playing": True},
                 {"t": 0.1, "type": "vad", "speaking": True},
                 {"t": 0.25, "type": "vad", "speaking": False},
                 {"t": 0.4, "type": "stt", "text": "yeah", "final": True},
                 {"t": 5, "type": "end"}))
    assert r["interrupts"] == []

def test_newer_partial_overrides_stale_final():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Book a flight.", "final": True},
                 {"t": 1.1, "type": "vad", "speaking": False},
                 {"t": 1.2, "type": "vad", "speaking": True},
                 {"t": 1.4, "type": "stt", "text": "to Bos", "final": False},
                 {"t": 1.5, "type": "vad", "speaking": False},
                 {"t": 9, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 4.5
    assert r["turns"][0]["text"] == "Book a flight. to Bos"

def test_closing_quote_counts_as_finished():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": 'He said "stop."', "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 5, "type": "end"}))
    assert r["turns"][0]["reply_at"] == 1.5

def test_bom_and_none():
    r = replay(['\ufeff{"t":1,"type":"end"}'])
    assert r["errors"] == [] and r["end"] == 1
    assert replay(None) == {"turns": [], "interrupts": [], "errors": [], "end": None}

def test_stray_tool_start_has_no_effect():
    r = replay(L({"t": 5, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 4, "type": "end"}))
    assert r["errors"] == [(1, "stray_tool")] and r["end"] == 4

def test_tool_start_right_at_deadline_is_not_stray():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.5, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 2, "type": "tool", "name": "x", "phase": "end"},
                 {"t": 3, "type": "end"}))
    assert r["errors"] == [] and r["turns"][0]["tool_time"] == 0.5

def test_config_min_above_slow_accepted():
    r = replay(L({"t": 0, "type": "config", "min_silence": 2},
                 {"t": 0, "type": "vad", "speaking": True},
                 {"t": 1, "type": "stt", "text": "Hi.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 9, "type": "end"}))
    assert r["errors"] == [] and r["turns"][0]["reply_at"] == 3

def test_report_odd_input():
    out = report({"turns": [{"reply_at": "bad", "latency": "x", "text": "a"}]})
    assert " -       bad" in out and "latency p50: -" in out
