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
    lines = L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
              {"t":2.5,"type":"user","text":"1 2 3 4"},"{bad",
              {"t":3.5,"type":"user","text":"billing please"},
              {"t":6.0,"type":"transfer","status":"busy"},
              {"t":9.0,"type":"transfer","status":"answered"},{"t":10,"type":"end"})
    r = run_call(lines)
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]

def test_no_answer():
    r = run_call(L({"t":5,"type":"end"}))
    assert r["outcome"] == "no_answer" and r["ended_at"] == 5.0

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":2,"type":"beep"},{"t":30,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":30,"type":"end"}))
    assert r["actions"][0] == {"t":6.0,"do":"say","prompt":"voicemail"}
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":30,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t":1.0,"do":"hangup"}]

def test_verify_failed_and_fillers():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello?"},
                   {"t":1.0,"type":"user","text":"uh"},{"t":1.2,"type":"user","text":"1111","conf":0.3},
                   {"t":3,"type":"dtmf","digit":"9"},{"t":3.1,"type":"dtmf","digit":"9"},
                   {"t":3.2,"type":"dtmf","digit":"9"},{"t":3.3,"type":"dtmf","digit":"9"},
                   {"t":4,"type":"user","text":"five five five five"},
                   {"t":5,"type":"user","text":"0000"},{"t":20,"type":"end"}))
    assert r["amd"] == "human" and r["outcome"] == "verify_failed"
    assert r["interrupts"] == [{"t":4.0,"prompt":"retry_verify"},{"t":5.0,"prompt":"retry_verify"}]
    assert r["actions"][-1] == {"t":7.0,"do":"hangup"}

def test_silence_handoff_and_hours():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"},
                   {"t":1,"type":"dtmf","digit":"1"},{"t":1.1,"type":"dtmf","digit":"2"},
                   {"t":1.2,"type":"dtmf","digit":"3"},{"t":1.3,"type":"dtmf","digit":"4"},
                   {"t":2,"type":"dtmf","digit":"3"},{"t":5,"type":"user","text":"no thanks"},
                   {"t":20,"type":"end"}))
    assert r["outcome"] == "completed" and r["steps"][-1] == "anything_else"
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"},{"t":60,"type":"end"}))
    p = [a.get("prompt") for a in r["actions"]]
    assert p[:3] == ["greet_verify","retry_verify","retry_verify"] and r["retries"] == 2
    assert r["actions"][-3:] == [{"t":23.5,"do":"transfer","to":"front_desk"},{"t":43.5,"do":"say","prompt":"transfer_failed"},{"t":45.5,"do":"hangup"}] and r["outcome"] == "transfer_failed"

def test_errors():
    r = run_call(L({"t":1,"type":"user","text":"x"},{"t":0,"type":"connect"},"","# c",
                   {"type":"amd"},{"t":1,"type":"zz"},{"t":1,"type":"amd","result":"x"},
                   {"t":1,"type":"connect"},{"t":1,"type":"transfer","status":"busy"},
                   {"t":0.5,"type":"beep"},{"t":2,"type":"end"},{"t":3,"type":"beep"}, 5, "[1]"))
    assert r["errors"] == [(1,"before_connect"),(5,"bad_t"),(6,"bad_type"),(7,"bad_field"),
                           (8,"dup_connect"),(9,"stray_transfer"),(10,"out_of_order"),(12,"after_end"),
                           (13,"bad_json"),(14,"bad_json")]
    assert r["outcome"] == "incomplete"
    summary(r)


def test_huge_int_t_and_conf_do_not_crash():
    from call_flow import run_call
    r = run_call(['{"t": ' + "9" * 400 + ', "type": "connect"}'])
    assert (1, "bad_t") in r["errors"]
    r = run_call(['{"t": 0, "type": "connect"}',
                  '{"t": 1, "type": "user", "text": "hi", "conf": ' + "9" * 400 + '}'])
    assert (2, "bad_field") in r["errors"]
