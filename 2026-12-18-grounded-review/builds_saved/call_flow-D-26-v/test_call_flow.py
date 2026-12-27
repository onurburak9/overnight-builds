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
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":2.5,"type":"user","text":"1 2 3 4"},"{oops",
                   {"t":3.5,"type":"user","text":"billing please"},
                   {"t":6,"type":"transfer","status":"busy"},
                   {"t":9,"type":"transfer","status":"answered"},{"t":10,"type":"end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":3,"type":"beep"},{"t":20,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t":1.0,"do":"hangup"}]

def test_wrong_pins():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":4,"type":"user","text":"1111"},{"t":7,"type":"user","text":"2222"},
                   {"t":10,"type":"dtmf","digit":"9"},{"t":10.5,"type":"dtmf","digit":"9"},
                   {"t":11,"type":"dtmf","digit":"9"},{"t":11.5,"type":"dtmf","digit":"9"},
                   {"t":20,"type":"end"}))
    assert r["outcome"] == "verify_failed", r
    assert r["actions"][-1] == {"t":13.5,"do":"hangup"}

def test_silence_handoff_and_hours():
    r = run_call(L({"t":0,"type":"connect"},{"t":60,"type":"end"}))
    p = [a.get("prompt") or a.get("to") for a in r["actions"]]
    assert p == ["greet_verify","retry_verify","retry_verify","transfer_notice","front_desk","transfer_failed",None], r
    assert r["amd"] == "unknown" and r["retries"] == 2 and r["outcome"] == "transfer_failed"
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello"},
                   {"t":3,"type":"dtmf","digit":"1"},{"t":3.2,"type":"dtmf","digit":"2"},
                   {"t":3.4,"type":"dtmf","digit":"3"},{"t":3.6,"type":"dtmf","digit":"4"},
                   {"t":4,"type":"user","text":"uh"},{"t":4.5,"type":"user","text":"hours","conf":0.3},
                   {"t":6,"type":"user","text":"what are your hours"},
                   {"t":9,"type":"user","text":"no thanks"},{"t":20,"type":"end"}))
    assert r["outcome"] == "completed" and r["interrupts"] == [] and r["ended_at"] == 11.0, r
    assert r["steps"] == ["detect","verify","menu","anything_else"]

def test_errors():
    r = run_call(["", "# c", {"x":1} if False else "[1]", '{"t":"a","type":"connect"}',
                  '{"t":1,"type":"zz"}', '{"t":1,"type":"user"}', '{"t":1,"type":"user","text":"x"}',
                  '{"t":2,"type":"connect"}', '{"t":1,"type":"connect"}', '{"t":3,"type":"connect"}',
                  '{"t":4,"type":"transfer","status":"answered"}', '{"t":5,"type":"end"}',
                  '{"t":6,"type":"hangup"}', None])
    assert r["errors"] == [(3,"bad_json"),(4,"bad_t"),(5,"bad_type"),(6,"bad_field"),(7,"before_connect"),
                           (9,"out_of_order"),(10,"dup_connect"),(11,"stray_transfer"),(13,"after_end"),(14,"bad_json")]
    assert run_call([])["outcome"] == "no_answer"
    print(summary(run_call([])))


BIG = "1" + "0" * 400

def test_huge_int_t_is_bad_t_not_crash():
    r = run_call(['{"t": 0, "type": "connect"}', '{"t": %s, "type": "connect"}' % BIG,
                  '{"t": 5, "type": "end"}'])
    assert r["errors"] == [(2, "bad_t")]

def test_huge_int_conf_is_bad_field_not_crash():
    r = run_call(['{"t": 0, "type": "connect"}',
                  '{"t": 1, "type": "user", "text": "hi", "conf": %s}' % BIG,
                  '{"t": 5, "type": "end"}'])
    assert r["errors"] == [(2, "bad_field")]
