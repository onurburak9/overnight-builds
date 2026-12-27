import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example_summary():
    lines = L({"t": 0.0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
              {"t": 2.5, "type": "user", "text": "1 2 3 4"}, "{bad",
              {"t": 3.5, "type": "user", "text": "billing please", "conf": 0.9},
              {"t": 6.0, "type": "transfer", "status": "busy"},
              {"t": 9.0, "type": "transfer", "status": "answered"},
              {"t": 9.0, "type": "end"})
    r = run_call(lines)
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
    assert summary(r) == exp
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["errors"] == [(4, "bad_json")]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["actions"] == [{"t": 3.0, "do": "say", "prompt": "voicemail"}, {"t": 15.0, "do": "hangup"}]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 20, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["hung_up_by"] == "agent"

def test_verify_failed_and_retries():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 11.0
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 100, "type": "end"}))
    prompts = [a.get("prompt") for a in r["actions"]]
    assert prompts[:4] == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice"]
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed"

def test_hours_dtmf_fillers():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 1.5, "type": "user", "text": "uh"},
                   {"t": 1.6, "type": "user", "text": "1234", "conf": 0.3},
                   {"t": 3.2, "type": "dtmf", "digit": "1"}, {"t": 3.4, "type": "dtmf", "digit": "2"},
                   {"t": 3.6, "type": "dtmf", "digit": "3"}, {"t": 3.8, "type": "dtmf", "digit": "4"},
                   {"t": 4.0, "type": "dtmf", "digit": "3"},
                   {"t": 7.0, "type": "user", "text": "no thanks"},
                   {"t": 20, "type": "end"}))
    assert r["verified"] and r["outcome"] == "completed" and r["hung_up_by"] == "agent"
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["interrupts"] == [{"t": 4.0, "prompt": "menu"}]

def test_errors():
    r = run_call(["", "# c", "[1]", '{"t":"x","type":"end"}', '{"t":1,"type":"zz"}',
                  '{"t":1,"type":"amd","result":"bot"}', '{"t":1,"type":"user","text":"hi"}',
                  '{"t":1,"type":"connect"}', '{"t":0.5,"type":"beep"}', '{"t":2,"type":"connect"}',
                  '{"t":2,"type":"transfer","status":"busy"}', '{"t":3,"type":"hangup"}',
                  '{"t":4,"type":"end"}', '{"t":5,"type":"beep"}', None, 5])
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
                           (7, "before_connect"), (9, "out_of_order"), (10, "dup_connect"),
                           (11, "stray_transfer"), (14, "after_end"), (15, "bad_json"), (16, "bad_json")]
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    assert run_call([])["outcome"] == "no_answer"
    assert run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "end"}))["outcome"] == "incomplete"

def test_huge_ints_do_not_crash():
    big = "1" + "0" * 400
    r = run_call(['{"t": %s, "type": "connect"}' % big])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"
    r = run_call(['{"t": 0, "type": "connect"}',
                  '{"t": 1, "type": "user", "text": "x", "conf": %s}' % big])
    assert r["errors"] == [(2, "bad_field")]

def test_silence_after_hours_reprompts():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hi"},
                   {"t": 3, "type": "dtmf", "digit": "1"}, {"t": 3.1, "type": "dtmf", "digit": "2"},
                   {"t": 3.2, "type": "dtmf", "digit": "3"}, {"t": 3.3, "type": "dtmf", "digit": "4"},
                   {"t": 6, "type": "dtmf", "digit": "3"}, {"t": 60, "type": "end"}))
    says = [(a["t"], a.get("prompt")) for a in r["actions"] if a["do"] == "say"]
    assert (6.0, "hours") in says and (13.0, "retry_menu") in says
    assert "goodbye" not in [p for _, p in says]
    assert r["retries"] == 2 and r["actions"][-1]["do"] in ("transfer", "hangup")
