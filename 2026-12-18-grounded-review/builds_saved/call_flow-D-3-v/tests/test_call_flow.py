import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example():
    lines = L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
              {"t":2.5,"type":"user","text":"1 2 3 4"}, "{bad",
              {"t":3.5,"type":"user","text":"billing please"},
              {"t":6.0,"type":"transfer","status":"busy"},
              {"t":9.0,"type":"transfer","status":"answered"},{"t":9.0,"type":"end"})
    r = run_call(lines)
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
    s = summary(r)
    exp = """CALL SUMMARY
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
    assert s == exp, s

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":2,"type":"beep"},{"t":20,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":20,"type":"end"}))
    assert r["actions"][0] == {"t":6.0,"do":"say","prompt":"voicemail"}
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":20,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"

def test_verify_fail_and_hours():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello?"},
        {"t":3,"type":"user","text":"1111"},{"t":6,"type":"user","text":"2222"},{"t":9,"type":"user","text":"3333"},{"t":30,"type":"end"}))
    assert r["outcome"] == "verify_failed" and r["retries"] == 2 and r["actions"][-1] == {"t":11.0,"do":"hangup"}
    ks = [{"t":3+i*0.2,"type":"dtmf","digit":d} for i,d in enumerate("1234")]
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},*ks,
        {"t":5,"type":"dtmf","digit":"3"},{"t":7.5,"type":"user","text":"no thanks"},{"t":30,"type":"end"}))
    assert r["outcome"] == "completed" and r["steps"] == ["detect","verify","menu","anything_else"], r

def test_silence_handoff_and_noise():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":1.5,"type":"user","text":"uh"},{"t":1.6,"type":"user","text":"1234","conf":0.3},{"t":100,"type":"end"}))
    assert r["interrupts"] == [] and r["retries"] == 2
    assert [a.get("prompt", a.get("to")) for a in r["actions"]] == ["greet_verify","retry_verify","retry_verify","transfer_notice","front_desk","transfer_failed",None]
    assert r["outcome"] == "transfer_failed"

def test_errors():
    r = run_call(["", "# c", '{"t":1,"type":"user","text":"x"}', '{"t":0,"type":"connect"}', '{"t":0,"type":"connect"}',
                  '{"t":"a","type":"x"}', '{"t":1,"type":"zz"}', '{"t":1,"type":"amd","result":"robot"}',
                  '{"t":0.5,"type":"transfer","status":"busy"}', '{"t":0.2,"type":"amd","result":"human"}',
                  '{"t":0.1,"type":"beep"}', '{"t":5,"type":"end"}', '{"t":6,"type":"beep"}', None, 5])
    assert r["errors"] == [(3,"before_connect"),(5,"dup_connect"),(6,"bad_t"),(7,"bad_type"),(8,"bad_field"),
                           (9,"stray_transfer"),(10,"out_of_order"),(11,"out_of_order"),(13,"after_end"),(14,"bad_json"),(15,"bad_json")], r["errors"]
    assert r["outcome"] == "incomplete"
    assert run_call([])["outcome"] == "no_answer"

def test_abandoned():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},{"t":2,"type":"hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller" and r["ended_at"] == 2.0
