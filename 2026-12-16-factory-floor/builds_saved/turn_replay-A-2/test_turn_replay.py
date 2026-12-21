import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_basic_turn_and_report():
    lines = L({"t":0,"type":"vad","speaking":True},
              {"t":1.0,"type":"stt","text":"What time is it?","final":True},
              "{bad",
              {"t":1.2,"type":"vad","speaking":False},
              {"t":1.8,"type":"tool","name":"clock","phase":"start"},
              {"t":2.05,"type":"tool","name":"clock","phase":"end"},
              {"t":2.112,"type":"agent_audio","playing":True},
              {"t":2.2,"type":"vad","speaking":True},
              {"t":2.6,"type":"end"})
    r = replay(lines)
    t = r["turns"][0]
    assert t["reply_at"] == 1.7 and t["user_end"] == 1.2
    assert abs(t["latency"] - 0.912) < 1e-9 and abs(t["tool_time"] - 0.25) < 1e-9
    assert r["interrupts"] == [{"at": 2.2 + 0.3, "turn": 1}] or abs(r["interrupts"][0]["at"]-2.5)<1e-9
    assert t["interrupted"] and r["errors"] == [(3, "bad_json")] and r["end"] == 2.6
    rep = report(r)
    assert " 1     1.700    0.912  0.250  yes  What time is it?\n" in rep
    assert rep.endswith("errors:\n  line 3: bad_json\n")

def test_errors_order():
    lines = ["", "# c", "[1]", '{"t":true,"type":"x"}', '{"t":1,"type":"x"}',
             '{"t":1,"type":"vad"}', '{"t":NaN,"type":"end"}',
             '{"t":5,"type":"vad","speaking":true}', '{"t":4,"type":"vad","speaking":false}',
             '{"t":6,"type":"config","min_silence":1}', '{"t":7,"type":"end"}',
             '{"t":1,"type":"vad","speaking":1}', '{"t":1,"type":"vad","speaking":false}']
    r = replay(lines)
    assert r["errors"] == [(3,"bad_json"),(4,"bad_t"),(5,"bad_type"),(6,"bad_field"),(7,"bad_t"),
                           (9,"out_of_order"),(10,"bad_config"),(12,"bad_field"),(13,"after_end")]

def test_config_first_and_partial_r3_r4():
    lines = L({"t":0,"type":"config","max_wait":1.0},
              {"t":0.5,"type":"stt","text":" hello there ","final":False},
              {"t":5,"type":"stt","text":"x","final":False})
    r = replay(lines)
    assert r["turns"][0]["reply_at"] == 1.0 and r["turns"][0]["text"] == "hello there"
    lines = L({"t":0,"type":"stt","text":"hi","final":True})
    # vad_off=0, slow 1.2: due 1.2 not fired (no clock)
    assert replay(lines)["turns"] == []
    lines = L({"t":3,"type":"stt","text":"hi.","final":True})
    assert replay(lines)["turns"][0]["reply_at"] == 3

def test_barge_in_transcript():
    lines = L({"t":0,"type":"agent_audio","playing":True},
              {"t":1,"type":"stt","text":"yeah ok","final":True},
              {"t":2,"type":"stt","text":"no, no","final":False},
              {"t":3,"type":"stt","text":"yeah","final":True},
              {"t":4,"type":"end"})
    r = replay(lines)
    assert r["interrupts"] == [{"at":2,"turn":None}]
    assert [(x["text"], x["reply_at"]) for x in r["turns"]] == [("no, no", 3.0), ("yeah", 3)]

def test_report_empty():
    assert report(replay([])) == ("TURN REPORT\nturns: 0  interrupts: 0  errors: 0\n"
        " #  reply_at  latency  tools  int  text\nlatency p50: -  p90: -  max: -\nerrors: none\n")
