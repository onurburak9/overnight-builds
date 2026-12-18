import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_r4_fires_at_t():
    r = replay(L({"t":0,"type":"vad","speaking":True},{"t":1,"type":"vad","speaking":False},
                 {"t":2,"type":"stt","text":"hi.","final":True}))
    assert r["turns"][0]["reply_at"] == 2 and r["turns"][0]["user_end"] == 1

def test_r3_partial_past_fires_at_due():
    r = replay(L({"t":0,"type":"stt","text":"hello","final":False},{"t":2,"type":"stt","text":"ok","final":False}))
    assert r["turns"] == []
    r = replay(L({"t":0,"type":"stt","text":" hello ","final":False},{"t":5,"type":"end"}))
    assert r["turns"][0]["reply_at"] == 3.0 and r["turns"][0]["text"] == "hello"

def test_tools_closed_at_first_audio_and_dropped():
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},
                 {"t":1,"type":"tool","name":"x","phase":"start"},
                 {"t":2,"type":"agent_audio","playing":True}))
    assert r["turns"][0]["tool_time"] == 1.0
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},
                 {"t":1,"type":"tool","name":"x","phase":"start"},
                 {"t":1,"type":"stt","text":"b.","final":True},
                 {"t":2,"type":"tool","name":"x","phase":"end"}))
    assert (3, "bad_tool") in r["errors"] or (4, "bad_tool") in r["errors"]

def test_play_turn_reset():
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},
                 {"t":1,"type":"agent_audio","playing":True},
                 {"t":2,"type":"agent_audio","playing":False},
                 {"t":3,"type":"agent_audio","playing":True},
                 {"t":3,"type":"stt","text":"stop now","final":False}))
    assert r["interrupts"] == [{"at":3,"turn":None}]
    assert r["turns"][0]["interrupted"] is False

def test_after_end_beats_out_of_order_and_bad_values():
    r = replay(L({"t":5,"type":"end"},{"t":1,"type":"vad","speaking":True},
                 {"t":1e999 if False else 10**400,"type":"vad","speaking":True},
                 {"t":6,"type":["x"]}, "[[[[" * 10000, "NaN"))
    assert r["errors"] == [(2,"after_end"),(3,"after_end"),(4,"bad_type"),(5,"bad_json"),(6,"bad_json")]

def test_percentile():
    lines = []
    t = 0
    for i in range(10):
        lines += [{"t":t,"type":"vad","speaking":True},{"t":t,"type":"vad","speaking":False},
                  {"t":t,"type":"stt","text":"a.","final":True},
                  {"t":t+0.5+(i+1)/10,"type":"agent_audio","playing":True},
                  {"t":t+3,"type":"agent_audio","playing":False}]
        t += 10
    out = report(replay(L(*lines)))
    assert "latency p50: 1.000  p90: 1.400  max: 1.500" in out

def test_report_example_format():
    res = {"turns":[{"n":1,"text":"What time is it?","reply_at":1.7,"latency":0.912,"tool_time":0.25,"interrupted":True},
                    {"n":2,"text":"ok","reply_at":6.0,"latency":None,"tool_time":0.0,"interrupted":False}],
           "interrupts":[{}],"errors":[(3,"bad_json")],"end":None}
    assert report(res) == """TURN REPORT
turns: 2  interrupts: 1  errors: 1
 #  reply_at  latency  tools  int  text
 1     1.700    0.912  0.250  yes  What time is it?
 2     6.000        -  0.000  no   ok
latency p50: 0.912  p90: 0.912  max: 0.912
errors:
  line 3: bad_json
"""
