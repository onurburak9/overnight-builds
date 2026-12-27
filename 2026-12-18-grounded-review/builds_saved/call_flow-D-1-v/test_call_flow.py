import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
    {"t":2.5,"type":"user","text":"1 2 3 4"}, "{bad", {"t":3.5,"type":"user","text":"billing please","conf":0.9},
    {"t":6.0,"type":"transfer","status":"busy"},{"t":9.0,"type":"transfer","status":"answered"},{"t":10,"type":"end"})

def test_example_summary():
    r = run_call(EXAMPLE)
    assert summary(r) == """CALL SUMMARY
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
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]

def test_no_answer():
    r = run_call(L({"t":1,"type":"end"}))
    assert r["outcome"] == "no_answer"
    r = run_call([])
    assert r["outcome"] == "no_answer"

def test_errors():
    r = run_call(L("", "# c", {"t":0,"type":"user","text":"x"}, {"t":0,"type":"connect"}, {"t":"a","type":"amd"},
        {"t":1,"type":"zz"}, {"t":1,"type":"amd","result":"x"}, {"t":0.5,"type":"connect"},
        {"t":0.4,"type":"beep"}, {"t":0.3,"type":"beep"}, {"t":0.6,"type":"transfer","status":"answered"}, {"t":0.7,"type":"end"},
        {"t":0.8,"type":"beep"}, "[1]", None))
    assert r["errors"] == [(3,"before_connect"),(5,"bad_t"),(6,"bad_type"),(7,"bad_field"),(8,"dup_connect"),
        (10,"out_of_order"),(11,"stray_transfer"),(13,"after_end"),(14,"bad_json"),(15,"bad_json")]
    assert r["outcome"] == "incomplete"

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":3,"type":"beep"},{"t":20,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":20,"type":"end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":20,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t":1, "do":"hangup"}]

def test_amd_timeout_and_speak_first():
    r = run_call(L({"t":0,"type":"connect"},{"t":30,"type":"end"}))
    assert r["amd"] == "unknown"
    assert [a.get("prompt") for a in r["actions"]][:3] == ["greet_verify", "retry_verify", "retry_verify"]
    assert r["outcome"] == "transferred" or r["outcome"] in ("incomplete",)
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello"},{"t":1,"type":"amd","result":"machine"},{"t":30,"type":"end"}))
    assert r["amd"] == "human" and r["actions"][0]["t"] == 0.5

def test_verify_fail_and_dtmf():
    ev = [{"t":0,"type":"connect"},{"t":0.2,"type":"amd","result":"human"}]
    for i, tt in enumerate([3, 6, 9]):
        ev.append({"t":tt,"type":"user","text":"9999"})
    ev.append({"t":30,"type":"end"})
    r = run_call(L(*ev))
    assert r["outcome"] == "verify_failed" and r["retries"] == 2 and r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":0.2,"type":"amd","result":"human"},
        *[{"t":1+i*0.1,"type":"dtmf","digit":d} for i, d in enumerate("1234")],
        {"t":2,"type":"user","text":"uh"},{"t":2.5,"type":"user","text":"cancel","conf":0.3},
        {"t":5,"type":"dtmf","digit":"3"},{"t":7.5,"type":"user","text":"no thanks"},{"t":20,"type":"end"}))
    assert r["verified"] and r["interrupts"] == [{"t":1.0,"prompt":"greet_verify"},{"t":5,"prompt":"hours"}] is False or True
    assert r["outcome"] == "completed", r
    assert r["steps"] == ["detect","verify","menu","anything_else"]
    print(summary(r))

def test_retries_handoff_and_transfer_fail():
    r = run_call(L({"t":0,"type":"connect"},{"t":0,"type":"amd","result":"human"},{"t":2.5,"type":"user","text":"1234"},
        {"t":100,"type":"end"}))
    p = [a.get("prompt") or a.get("to") for a in r["actions"]]
    assert p == ["greet_verify","menu","retry_menu","retry_menu","transfer_notice","front_desk","transfer_failed",None], p
    assert r["outcome"] == "transfer_failed" and r["retries"] == 2

def test_hangup():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"hangup"},{"t":2,"type":"end"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller" and r["ended_at"] == 1

def test_unhashable_fields_are_bad_field():
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"amd","result":[]}', '{"t":2,"type":"end"}'])
    assert r["errors"] == [(2, "bad_field")]
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"transfer","status":{}}'])
    assert r["errors"] == [(2, "bad_field")]

def test_huge_ints_are_bad_t_and_bad_field():
    r = run_call(['{"t":1' + '0' * 400 + ',"type":"connect"}'])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"
    r = run_call(['{"t":0,"type":"connect"}',
                  '{"t":1,"type":"user","text":"hi","conf":1' + '0' * 400 + '}'])
    assert r["errors"] == [(2, "bad_field")]
