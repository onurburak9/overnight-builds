import json
from call_flow import run_call

BIG = "9" * 400

def test_huge_int_t_and_conf_recorded_not_crash():
    r = run_call(['{"t":0,"type":"connect"}', '{"t":%s,"type":"end"}' % BIG])
    assert r["errors"] == [(2, "bad_t")]
    r = run_call(['{"t":0,"type":"connect"}',
                  '{"t":1,"type":"user","text":"hi","conf":%s}' % BIG])
    assert r["errors"] == [(2, "bad_field")]

def test_unhashable_result_status():
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"amd","result":[]}'])
    assert r["errors"] == [(2, "bad_field")]
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"transfer","status":{}}'])
    assert r["errors"] == [(2, "bad_field")]

def test_silence_after_hours_reprompts():
    ev = [{"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
          {"t":3,"type":"user","text":"1234"},{"t":5,"type":"user","text":"hours"},
          {"t":30,"type":"end"}]
    r = run_call([json.dumps(e) for e in ev])
    prompts = [a.get("prompt") for a in r["actions"] if a["do"] == "say"]
    assert prompts[:4] == ["greet_verify", "menu", "hours", "retry_menu"]
    assert "goodbye" not in prompts
    assert r["retries"] >= 1
    r = run_call([json.dumps(e) for e in ev[:-1]] + [json.dumps({"t":100,"type":"end"})])
    assert r["outcome"] == "transfer_failed"
    assert {"t": r["actions"][-3]["t"], "do": "transfer", "to": "front_desk"} == r["actions"][-3]
