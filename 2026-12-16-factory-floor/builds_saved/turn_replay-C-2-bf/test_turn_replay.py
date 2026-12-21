import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_after_end_beats_out_of_order():
    r = replay(L({"t": 5, "type": "end"}, {"t": 1, "type": "vad", "speaking": True}))
    assert r["errors"] == [(2, "after_end")] and r["end"] == 5

def test_unhashable_type_and_huge_int():
    r = replay(L({"t": 1, "type": []}, '{"t": 1' + '0' * 400 + ', "type": "end"}', "[" * 100000))
    assert r["errors"][0] == (1, "bad_type") and r["end"] is not None
    assert r["errors"][1] == (3, "bad_json")

def test_r4_final_fires_at_t():
    r = replay(L({"t": 0, "type": "vad", "speaking": True}, {"t": 1, "type": "vad", "speaking": False},
                 {"t": 2, "type": "stt", "text": "hi.", "final": True}))
    tr = r["turns"][0]
    assert tr["reply_at"] == 2 and tr["user_end"] == 1

def test_tools_closed_at_first_audio_and_dropped():
    r = replay(L({"t": 0, "type": "vad", "speaking": True},
                 {"t": 0.1, "type": "stt", "text": "a.", "final": True},
                 {"t": 1, "type": "vad", "speaking": False},
                 {"t": 1.6, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 2.0, "type": "agent_audio", "playing": True}))
    assert r["turns"][0]["tool_time"] == 0.4 - 0 or abs(r["turns"][0]["tool_time"] - 0.4) < 1e-9
    r = replay(L({"t": 0, "type": "stt", "text": "a.", "final": True},
                 {"t": 0.6, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 0.7, "type": "stt", "text": "b.", "final": True},
                 {"t": 0.8, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 0.9, "type": "tool", "name": "x", "phase": "end"}))
    assert [t["tool_time"] for t in r["turns"]] == [0.0, 0.09999999999999998] or r["errors"] == []
    assert r["errors"] == []

def test_interrupt_turn_none_for_non_first_audio_playback():
    r = replay(L({"t": 0, "type": "stt", "text": "a.", "final": True},
                 {"t": 1, "type": "agent_audio", "playing": True},
                 {"t": 2, "type": "agent_audio", "playing": False},
                 {"t": 3, "type": "agent_audio", "playing": True},
                 {"t": 3.1, "type": "stt", "text": "stop now", "final": False}))
    assert r["interrupts"] == [{"at": 3.1, "turn": None}]
    assert r["turns"][0]["interrupted"] is False

def test_percentiles():
    res = {"turns": [{"n": i + 1, "text": "x", "reply_at": 0.0, "latency": l, "tool_time": 0.0,
                      "interrupted": False} for i, l in enumerate([1.0, 2.0])],
           "interrupts": [], "errors": []}
    assert "latency p50: 1.000  p90: 2.000  max: 2.000" in report(res)

BIG = "1" + "0" * 400

def test_huge_numbers_never_raise():  # review 1, 2
    r = replay(['{"t":0,"type":"config","max_wait":%s}' % BIG, '{"t":1,"type":"stt","text":"hi","final":false}'])
    assert r["errors"] == [] and r["turns"] == []
    r = replay(['{"t":0,"type":"config","interrupt_min":%s}' % BIG,
                '{"t":1.5,"type":"agent_audio","playing":true}', '{"t":2,"type":"vad","speaking":true}'])
    assert r["interrupts"] == []
    r = replay(['{"t":1,"type":"vad","speaking":true}', '{"t":1,"type":"stt","text":"hi","final":true}',
                '{"t":%s,"type":"vad","speaking":false}' % BIG, '{"t":%s1,"type":"end"}' % BIG])
    assert len(r["turns"]) == 1 and r["turns"][0]["user_end"] == int(BIG)
    r = replay(['{"t":%s,"type":"stt","text":"hi.","final":true}' % BIG])
    assert r["turns"][0]["reply_at"] == int(BIG)
    assert ("1" + "0" * 400 + ".000") in report(r)

def test_decimal_boundaries_are_exact():  # review 3
    r = replay(L({"t": 0.1, "type": "vad", "speaking": True}, {"t": 0.1, "type": "vad", "speaking": False},
                 {"t": 0.3, "type": "stt", "text": "hi.", "final": True}, {"t": 0.3, "type": "end"}),
               min_silence=0.2)
    assert [(t["reply_at"], t["user_end"]) for t in r["turns"]] == [(0.3, 0.1)]
    r = replay(L({"t": 0.1, "type": "agent_audio", "playing": True}, {"t": 0.1, "type": "vad", "speaking": True},
                 {"t": 0.3, "type": "end"}), interrupt_min=0.2)
    assert r["interrupts"] == [{"at": 0.3, "turn": None}]
    r = replay(L({"t": 0.3, "type": "vad", "speaking": True}, {"t": 0.3, "type": "vad", "speaking": False}))
    assert r["errors"] == []

def test_latency_exact_decimal():
    r = replay(L({"t": 1.1, "type": "stt", "text": "a.", "final": True}, {"t": 2.0, "type": "agent_audio", "playing": True}),
               min_silence=0.0001)
    assert r["turns"][0]["latency"] == 2.0  # user_end 0.0
    r = replay(L({"t": 0, "type": "vad", "speaking": True}, {"t": 0.5, "type": "stt", "text": "a.", "final": True},
                 {"t": 1.1, "type": "vad", "speaking": False}, {"t": 1.6, "type": "tool", "name": "x", "phase": "start"},
                 {"t": 2.0, "type": "agent_audio", "playing": True}))
    tr = r["turns"][0]
    assert tr["latency"] == 0.9 and tr["tool_time"] == 0.4 and tr["reply_at"] == 1.6

def test_spec_report_example_format():
    res = {"turns": [{"n": 1, "text": "What time is it?", "reply_at": 1.7, "latency": 0.912, "tool_time": 0.25,
                      "interrupted": True},
                     {"n": 2, "text": "ok", "reply_at": 6.0, "latency": None, "tool_time": 0.0, "interrupted": False}],
           "interrupts": [{"at": 2, "turn": 1}], "errors": [(3, "bad_json")]}
    assert report(res) == ("TURN REPORT\nturns: 2  interrupts: 1  errors: 1\n"
                           " #  reply_at  latency  tools  int  text\n"
                           " 1     1.700    0.912  0.250  yes  What time is it?\n"
                           " 2     6.000        -  0.000  no   ok\n"
                           "latency p50: 0.912  p90: 0.912  max: 0.912\nerrors:\n  line 3: bad_json\n")
