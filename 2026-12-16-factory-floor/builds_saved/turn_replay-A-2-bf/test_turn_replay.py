import json
from turn_replay import replay, report

def L(*evs):
    return [json.dumps(e) if isinstance(e, dict) else e for e in evs]

def test_r4_fires_at_t():
    r = replay(L({"t":0,"type":"vad","speaking":True},{"t":1,"type":"vad","speaking":False},
                 {"t":3,"type":"stt","text":"hi.","final":True}))
    assert r["turns"][0]["reply_at"] == 3 and r["turns"][0]["user_end"] == 1

def test_tools_closed_on_first_audio_and_dropped_on_new_turn():
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},
                 {"t":1,"type":"tool","name":"x","phase":"start"},
                 {"t":1.5,"type":"agent_audio","playing":True}))
    assert r["turns"][0]["tool_time"] == 0.5
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},
                 {"t":1,"type":"tool","name":"x","phase":"start"},
                 {"t":1.0,"type":"stt","text":"b.","final":True},
                 {"t":2,"type":"tool","name":"x","phase":"end"}))
    assert len(r["turns"]) == 2 and r["errors"] == [(4, "bad_tool")]

def test_after_end_precedes_out_of_order():
    r = replay(L({"t":5,"type":"end"},{"t":1,"type":"vad","speaking":True},
                 {"t":6,"type":"config"},'{"t":1}'))
    assert r["errors"] == [(2,"after_end"),(3,"after_end"),(4,"bad_type")]

def test_play_turn_reset():
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},
                 {"t":1,"type":"agent_audio","playing":True},
                 {"t":2,"type":"agent_audio","playing":False},
                 {"t":3,"type":"agent_audio","playing":True},
                 {"t":4,"type":"stt","text":"no no","final":False}))
    assert r["interrupts"] == [{"at":4,"turn":None}]

def test_bad_inputs_no_raise():
    r = replay(['{"t":1,"type":[1]}', '[' * 100000, '{"t":1e400}', '{"t":%d,"type":"end"}' % 10**400, '{"t":true,"type":"end"}'])
    assert [c for _, c in r["errors"]] == ["bad_type","bad_json","bad_json","bad_t","bad_t"] or \
           [c for _, c in r["errors"]][0] == "bad_type"

def test_percentiles():
    res = {"turns":[{"n":i+1,"text":"x","reply_at":1.0,"latency":v,"tool_time":0.0,"interrupted":False} for i,v in enumerate([1.0,2.0])],
           "interrupts":[],"errors":[],"end":None}
    assert "latency p50: 1.000  p90: 2.000  max: 2.000\n" in report(res)

def test_report_example():
    res = {"turns":[{"n":1,"text":"What time is it?","reply_at":1.7,"latency":0.912,"tool_time":0.25,"interrupted":True},
                    {"n":2,"text":"ok","reply_at":6.0,"latency":None,"tool_time":0.0,"interrupted":False}],
           "interrupts":[{"at":1,"turn":1}],"errors":[(3,"bad_json")],"end":None}
    assert report(res) == ("TURN REPORT\nturns: 2  interrupts: 1  errors: 1\n #  reply_at  latency  tools  int  text\n"
        " 1     1.700    0.912  0.250  yes  What time is it?\n 2     6.000        -  0.000  no   ok\n"
        "latency p50: 0.912  p90: 0.912  max: 0.912\nerrors:\n  line 3: bad_json\n")
