import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example():
    lines = L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
              {"t":2.5,"type":"user","text":"1 2 3 4"},"{oops",
              {"t":3.5,"type":"user","text":"billing please"},
              {"t":6.0,"type":"transfer","status":"failed"},
              {"t":9.0,"type":"transfer","status":"answered"},{"t":10,"type":"end"})
    r = run_call(lines)
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
    assert r["errors"] == [(4, "bad_json")]
    expected = """CALL SUMMARY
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
    assert summary(r) == expected

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":3,"type":"beep"},{"t":20,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["steps"] == ["detect","vm"]
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":20,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["ended_at"] == 1.0

def test_verify_failed_and_hours_completed():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":4,"type":"user","text":"1111"},{"t":7,"type":"user","text":"2222"},
                   {"t":10,"type":"user","text":"three three three three"},{"t":30,"type":"end"}))
    assert r["outcome"] == "verify_failed" and r["hung_up_by"] == "agent" and r["ended_at"] == 12.0
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello?"},
                   *[{"t":3+i*0.1,"type":"dtmf","digit":d} for i,d in enumerate("1234")],
                   {"t":4,"type":"dtmf","digit":"3"},{"t":7,"type":"user","text":"no thanks"},
                   {"t":30,"type":"end"}))
    assert r["amd"] == "human" and r["verified"]
    assert r["outcome"] == "completed", r
    assert r["steps"] == ["detect","verify","menu","anything_else"]

def test_silence_handoff_and_errors():
    r = run_call(L({"t":0,"type":"connect"},{"t":5,"type":"end"}))
    assert r["outcome"] == "incomplete"
    r = run_call(L({"t":0,"type":"connect"},{"t":100,"type":"end"}))
    # amd timeout 3 -> greet 3, retry 10, retry 17, handoff 24, transfer 26, timeout 46 -> fail say 46, hangup 48
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed", r["actions"]
    r = run_call(["", "# c", "[]", '{"t":-1,"type":"x"}', '{"t":1,"type":"x"}',
                  '{"t":1,"type":"user"}', '{"t":1,"type":"user","text":"hi"}',
                  '{"t":0,"type":"connect"}', '{"t":0,"type":"connect"}',
                  '{"t":0.5,"type":"transfer","status":"busy"}', '{"t":0.2,"type":"beep"}',
                  '{"t":1,"type":"end"}', '{"t":2,"type":"beep"}', None, 5])
    assert r["errors"] == [(3,"bad_json"),(4,"bad_t"),(5,"bad_type"),(6,"bad_field"),
        (7,"before_connect"),(9,"dup_connect"),(10,"stray_transfer"),(11,"out_of_order"),
        (13,"after_end"),(14,"bad_json"),(15,"bad_json")]
    assert run_call([])["outcome"] == "no_answer"
    summary(run_call([]))

def test_fillers_low_conf():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":1.5,"type":"user","text":"uh"},{"t":1.7,"type":"user","text":"1234","conf":0.3},
                   {"t":3.5,"type":"user","text":"1234"},{"t":4,"type":"user","text":"cancel","conf":0.4},
                   {"t":4.6,"type":"hangup"},{"t":9,"type":"end"}))
    assert r["interrupts"] == [] and r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"

def test_huge_int_t_and_conf_no_crash():
    big = "9" * 400
    r = run_call(['{"t": ' + big + ', "type": "connect"}'])
    assert r["errors"] == [(1, "bad_t")]
    r = run_call(['{"t": 0, "type": "connect"}',
                  '{"t": 1, "type": "user", "text": "hi", "conf": ' + big + '}'])
    assert (2, "bad_field") in r["errors"]
    summary(r)
