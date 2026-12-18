import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_basic_turn_and_report():
    lines = L({"t":0,"type":"vad","speaking":True},
              {"t":1.0,"type":"stt","text":"What time is it?","final":True},
              "{bad",
              {"t":1.2,"type":"vad","speaking":False},
              {"t":1.75,"type":"tool","name":"clock","phase":"start"},
              {"t":2.0,"type":"tool","name":"clock","phase":"end"},
              {"t":2.112,"type":"agent_audio","playing":True},
              {"t":2.5,"type":"vad","speaking":True},
              {"t":3.0,"type":"agent_audio","playing":False},
              {"t":3.0,"type":"vad","speaking":False},
              {"t":3.0,"type":"stt","text":"ok","final":False},
              {"t":6.0,"type":"end"})
    r = replay(lines)
    assert r["errors"] == [(3, "bad_json")]
    t1 = r["turns"][0]
    assert t1["reply_at"] == 1.7 and t1["user_end"] == 1.2
    assert abs(t1["latency"] - 0.912) < 1e-9 and abs(t1["tool_time"] - 0.25) < 1e-9
    assert r["interrupts"] == [{"at": 2.8, "turn": 1}] or abs(r["interrupts"][0]["at"]-2.8)<1e-9
    assert t1["interrupted"]
    assert r["turns"][1]["text"] == "ok" and r["turns"][1]["reply_at"] == 6.0
    assert r["end"] == 6.0
    print(report(r))
    assert report(r) == ("TURN REPORT\nturns: 2  interrupts: 1  errors: 1\n"
        " #  reply_at  latency  tools  int  text\n"
        " 1     1.700    0.912  0.250  yes  What time is it?\n"
        " 2     6.000        -  0.000  no   ok\n"
        "latency p50: 0.912  p90: 0.912  max: 0.912\nerrors:\n  line 3: bad_json\n")

def test_errors_order():
    lines = L("", "# c", "[1]", {"t":True,"type":"x"}, {"t":1,"type":"zzz"},
              {"t":1,"type":"vad","speaking":1}, {"t":float("nan"),"type":"end"},
              {"t":5,"type":"vad","speaking":True}, {"t":4,"type":"vad","speaking":False},
              {"t":5,"type":"config","min_silence":1}, {"t":6,"type":"end"},
              {"t":1,"type":"end"}, {"t":7,"type":"vad"})
    r = replay(lines)
    assert r["errors"] == [(3,"bad_json"),(4,"bad_t"),(5,"bad_type"),(6,"bad_field"),
        (7,"bad_t"),(9,"out_of_order"),(10,"bad_config"),(12,"after_end"),(13,"bad_field")]

def test_config_first_after_bad_config_and_g3():
    r = replay(L({"t":0,"type":"config","foo":1},{"t":0,"type":"config","min_silence":2}))
    assert r["errors"] == [(1,"bad_config")]
    r = replay(L({"t":0,"type":"tool","name":"a","phase":"start"},{"t":0,"type":"config"}))
    assert r["errors"] == [(1,"stray_tool"),(2,"bad_config")]
    r = replay(L({"t":0,"type":"config","slow_silence":2},
                 {"t":1,"type":"stt","text":"hi","final":True},
                 {"t":2.5,"type":"end"}))
    assert r["turns"][0]["reply_at"] == 2
    
def test_r4_final_fires_at_t_and_partial_past():
    r = replay(L({"t":5,"type":"stt","text":"hello.","final":True}))
    assert r["turns"][0]["reply_at"] == 5 and r["turns"][0]["user_end"] == 0
    r = replay(L({"t":5,"type":"stt","text":"hello","final":False}))
    assert r["turns"][0]["reply_at"] == 3.0

def test_barge_in_transcripts():
    r = replay(L({"t":0,"type":"agent_audio","playing":True},
                 {"t":0.1,"type":"vad","speaking":True},
                 {"t":0.2,"type":"stt","text":"yeah ok","final":True},
                 {"t":0.3,"type":"stt","text":"no, no","final":False},
                 {"t":0.35,"type":"stt","text":"yeah","final":True},
                 {"t":1,"type":"vad","speaking":False},
                 {"t":5,"type":"end"}))
    assert r["interrupts"] == [{"at":0.3,"turn":None}]
    assert r["turns"][0]["text"] == "yeah"

def test_report_empty_and_truncate():
    r = replay([])
    assert report(r) == ("TURN REPORT\nturns: 0  interrupts: 0  errors: 0\n"
        " #  reply_at  latency  tools  int  text\nlatency p50: -  p90: -  max: -\nerrors: none\n")
    r = replay(L({"t":1,"type":"stt","text":"a"*31,"final":True},{"t":3,"type":"end"}))
    assert report(r).splitlines()[3].endswith("a"*27+"...")
