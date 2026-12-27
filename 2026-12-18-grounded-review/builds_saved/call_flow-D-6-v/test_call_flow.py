import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = """CALL SUMMARY
outcome: transferred -> front_desk
amd: human  verified: yes  retries: 0  interrupts: 2  errors: 1
ended: 9.000  by: -
     t  action    detail
 1.000  say       greet_verify
 2.500  say       menu
 3.500  say       transfer_notice
 5.500  transfer  billing
 6.000  transfer  front_desk
errors:
  line 4: bad_json"""

def test_example():
    r = run_call(L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
        {"t":2.5,"type":"user","text":"1 2 3 4"},"{oops",{"t":3.5,"type":"user","text":"billing please"},
        {"t":6.0,"type":"transfer","status":"busy"},{"t":9.0,"type":"transfer","status":"answered"},
        {"t":10,"type":"end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]
    assert r["errors"] == [(4,"bad_json")]

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":2,"type":"beep"},{"t":20,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0
    assert r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":20,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["ended_at"] == 1.0
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":30,"type":"end"}))
    assert r["actions"][0] == {"t":6.0,"do":"say","prompt":"voicemail"}

def test_wrong_pins_and_retries():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello"},
        {"t":3,"type":"user","text":"1111"},{"t":6,"type":"user","text":"2222"},
        {"t":9,"type":"user","text":"3333"},{"t":20,"type":"end"}))
    assert r["amd"] == "human" and r["outcome"] == "verify_failed"
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify","retry_verify","retry_verify","goodbye",None]
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},{"t":60,"type":"end"}))
    # silence: 8 retry, 15 retry, 22 handoff
    assert r["retries"] == 2 and r["actions"][3]["prompt"] == "transfer_notice"
    assert r["actions"][3]["t"] == 22.0 and r["actions"][4] == {"t":24.0,"do":"transfer","to":"front_desk"}
    assert r["outcome"] == "transfer_failed" and r["ended_at"] == 46.0

def test_dtmf_hours_and_errors():
    r = run_call(L("# comment","",{"t":0,"type":"connect"},{"t":0,"type":"connect"},
        {"t":1,"type":"amd","result":"unknown"},
        {"t":1.5,"type":"dtmf","digit":"1"},{"t":1.6,"type":"dtmf","digit":"2"},
        {"t":1.7,"type":"dtmf","digit":"3"},{"t":1.8,"type":"dtmf","digit":"4"},
        {"t":1.2,"type":"user","text":"x"},{"t":2,"type":"user","text":"uh"},
        {"t":2.1,"type":"user","text":"hours","conf":0.3},
        {"t":4,"type":"dtmf","digit":"3"},{"t":5,"type":"user","text":"no thanks"},
        {"t":5.5,"type":"transfer","status":"busy"},{"t":"x","type":"user"},
        {"t":6,"type":"bogus"},{"t":6,"type":"dtmf","digit":"12"},
        {"t":8,"type":"end"},{"t":9,"type":"end"}))
    assert r["outcome"] == "completed" and r["hung_up_by"] == "agent" and r["ended_at"] == 7.0
    assert r["interrupts"] == [{"t":1.5,"prompt":"greet_verify"},{"t":5.0,"prompt":"hours"}]
    assert r["errors"] == [(4,"dup_connect"),(10,"out_of_order"),(15,"stray_transfer"),(16,"bad_t"),
                           (17,"bad_type"),(18,"bad_field"),(20,"after_end")]
    assert r["steps"] == ["detect","verify","menu","anything_else"]

def test_no_answer_and_abandon():
    r = run_call(L({"t":1,"type":"user","text":"hi"},{"t":5,"type":"end"}))
    assert r["outcome"] == "no_answer" and r["errors"] == [(1,"before_connect")]
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},{"t":2,"type":"hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call([None, 5, "[1]"])
    assert r["outcome"] == "no_answer" and [c for _, c in r["errors"]] == ["bad_json"]*3
    print(summary(r))

def test_transfer_failed():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":2,"type":"user","text":"1234"},{"t":3,"type":"dtmf","digit":"0"},
        {"t":6,"type":"transfer","status":"failed"},{"t":10,"type":"end"}))
    assert r["outcome"] == "transfer_failed" and r["ended_at"] == 8.0
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":2,"type":"user","text":"1234"},{"t":3,"type":"user","text":"cancel"},
        {"t":100,"type":"end"}))
    tr = [a for a in r["actions"] if a["do"]=="transfer"]
    assert tr == [{"t":5.0,"do":"transfer","to":"retention"},{"t":25.0,"do":"transfer","to":"front_desk"}]
    assert r["outcome"] == "transfer_failed"
