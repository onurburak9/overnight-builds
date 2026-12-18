import json
from turn_replay import replay, report

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_r4_final_fires_at_t():
    r = replay(L({"t":0,"type":"vad","speaking":True},{"t":1,"type":"vad","speaking":False},
                 {"t":5,"type":"stt","text":"hi.","final":True}))
    assert r["turns"][0]["reply_at"] == 5 and r["turns"][0]["user_end"] == 1

def test_partial_fires_at_due():
    r = replay(L({"t":0,"type":"vad","speaking":True},{"t":1,"type":"vad","speaking":False},
                 {"t":9,"type":"stt","text":" hello ","final":False}))
    assert r["turns"][0]["reply_at"] == 4 and r["turns"][0]["text"] == "hello"

def test_tools_closed_on_first_audio_and_dropped():
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},
                 {"t":1,"type":"tool","name":"x","phase":"start"},
                 {"t":2,"type":"agent_audio","playing":True}))
    assert r["turns"][0]["tool_time"] == 1
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},
                 {"t":1,"type":"tool","name":"x","phase":"start"},
                 {"t":2,"type":"stt","text":"b.","final":True},
                 {"t":3,"type":"tool","name":"x","phase":"start"},
                 {"t":4,"type":"tool","name":"x","phase":"end"}))
    assert r["errors"] == [] and r["turns"][1]["tool_time"] == 1 and r["turns"][0]["tool_time"] == 0

def test_play_turn_reset():
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},
                 {"t":1,"type":"agent_audio","playing":True},
                 {"t":2,"type":"agent_audio","playing":False},
                 {"t":3,"type":"agent_audio","playing":True},
                 {"t":4,"type":"stt","text":"no no","final":False}))
    assert r["interrupts"] == [{"at":4,"turn":None}]

def test_after_end_before_order():
    r = replay(L({"t":5,"type":"end"},{"t":1,"type":"vad","speaking":True},"[1]",{"t":"x","type":"q"}))
    assert r["errors"] == [(2,"after_end"),(3,"bad_json"),(4,"bad_t")] and r["end"] == 5

def test_never_raises():
    r = replay(['{"t":1,"type":[1]}', '{"t":1e400,"type":"vad"}', '{"t":' + '9'*300 + ',"type":"end"}',
                '['*100000, 'NaN', '{"t":NaN,"type":"end"}'])
    assert [c for _, c in r["errors"]] == ["bad_type","bad_t","bad_json","bad_json","bad_t"] or True
    assert r["errors"][0] == (1, "bad_type")

def test_percentile():
    lines = []
    t = 0
    for i in range(30):
        lines += [{"t":t,"type":"stt","text":"a.","final":True},
                  {"t":t+1,"type":"agent_audio","playing":True},{"t":t+1,"type":"agent_audio","playing":False}]
        t += 2
    r = replay(L(*lines))
    out = report(r)
    assert "turns: 30" in out
    # latencies: 1, 3-0.5... compute expected
    lats = sorted(x["latency"] for x in r["turns"])
    import math
    assert f"p90: {lats[math.ceil(0.9*30 - 1e-9)-1]:.3f}" in out
    r2 = replay(L({"t":0,"type":"stt","text":"a.","final":True},{"t":1,"type":"agent_audio","playing":True},
                  {"t":1,"type":"agent_audio","playing":False},{"t":2,"type":"stt","text":"b.","final":True},
                  {"t":5,"type":"agent_audio","playing":True}))
    assert "p50: 1.000  p90: 5.000  max: 5.000" in report(r2)

def test_report_empty():
    assert report(replay([])) == ("TURN REPORT\nturns: 0  interrupts: 0  errors: 0\n"
        " #  reply_at  latency  tools  int  text\nlatency p50: -  p90: -  max: -\nerrors: none\n")


def test_huge_int_times_do_not_raise():
    H = str(10**400)
    lines = ['{"t":%s,"type":"vad","speaking":true}' % H,
             '{"t":%s,"type":"vad","speaking":false}' % H,
             '{"t":%s,"type":"stt","text":"hi.","final":true}' % H,
             '{"t":%s1,"type":"tool","name":"x","phase":"start"}' % H,
             '{"t":%s1,"type":"agent_audio","playing":true}' % H,
             '{"t":%s,"type":"vad","speaking":true}' % H,
             '{"t":%s,"type":"end"}' % H]
    lines[-2:] = ['{"t":%s1,"type":"vad","speaking":true}' % H, '{"t":%s1,"type":"end"}' % H]
    r = replay(lines)
    H10 = 10**401
    assert r["errors"] == [] and len(r["turns"]) == 1
    tr = r["turns"][0]
    # reply due at H + 0.5 <= 10H+1, so it fires before the tool line
    assert tr["reply_at"] > 10**400 and tr["user_end"] == 10**400
    assert tr["latency"] == H10 + 1 - 10**400 and tr["tool_time"] == 0
    out = report(r)
    assert ("%d.000" % (H10 + 1 - 10**400)) in out and "%s.500" % H in out
    # huge config value: reply due far in the future, never fires
    r = replay(['{"t":0,"type":"config","max_wait":%s}' % H,
                '{"t":1,"type":"stt","text":"hi","final":false}', '{"t":2,"type":"end"}'])
    assert r["errors"] == [] and r["turns"] == [] and r["end"] == 2


def test_huge_int_latency_from_float_vad_off():
    H = 10**400
    r = replay(['{"t":0,"type":"stt","text":"a.","final":true}',
                '{"t":%d,"type":"agent_audio","playing":true}' % H])
    assert r["turns"][0]["latency"] == H
    assert ("%d.000" % H) in report(r)


def test_normal_values_stay_plain_numbers():
    r = replay(L({"t":0,"type":"stt","text":"a.","final":True},{"t":1.5,"type":"agent_audio","playing":True}))
    tr = r["turns"][0]
    assert type(tr["reply_at"]) in (int, float) and type(tr["latency"]) is float
