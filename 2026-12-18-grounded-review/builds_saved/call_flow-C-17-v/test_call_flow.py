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
        {"t":2.5,"type":"user","text":"1234","conf":0.9}, "{bad",
        {"t":3.5,"type":"user","text":"billing please"},
        {"t":6.0,"type":"transfer","status":"busy"},
        {"t":9.0,"type":"transfer","status":"answered"},{"t":10,"type":"end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]
    assert r["interrupts"] == [{"t":2.5,"prompt":"greet_verify"},{"t":3.5,"prompt":"menu"}]

def test_no_answer():
    r = run_call(L({"t":0,"type":"end"}))
    assert r["outcome"] == "no_answer"

def test_machine_vm():
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},
                   {"t":4,"type":"beep"},{"t":30,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},{"t":30,"type":"end"}),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["ended_at"] == 2.0

def test_beep_timeout():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":30,"type":"end"}))
    assert r["actions"][0] == {"t":6.0,"do":"say","prompt":"voicemail"}
    assert r["ended_at"] == 18.0

def test_speaks_first_and_dtmf_pin_hours_completed():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello?"},
        {"t":3,"type":"dtmf","digit":"1"},{"t":3.2,"type":"dtmf","digit":"2"},
        {"t":3.4,"type":"dtmf","digit":"3"},{"t":3.6,"type":"dtmf","digit":"4"},
        {"t":4,"type":"dtmf","digit":"3"},{"t":7,"type":"user","text":"no thanks"},
        {"t":20,"type":"end"}))
    assert r["amd"] == "human" and r["verified"]
    assert r["outcome"] == "completed" and r["ended_at"] == 9.0 and r["hung_up_by"] == "agent"
    assert r["steps"] == ["detect","verify","menu","anything_else"]

def test_wrong_pins():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":4,"type":"user","text":"1111"},{"t":7,"type":"user","text":"2222"},
        {"t":10,"type":"user","text":"3333"},{"t":20,"type":"end"}))
    assert r["outcome"] == "verify_failed"
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify","retry_verify","retry_verify","goodbye",None]

def test_silence_handoff():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},{"t":60,"type":"end"}))
    # greet 1, retry 8, retry 15, notice 22, transfer 24
    assert [a["t"] for a in r["actions"]] == [1.0, 8.0, 15.0, 22.0, 24.0, 44.0, 46.0]
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed"

def test_filler_and_lowconf_no_interrupt():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":1.5,"type":"user","text":"uh"},{"t":2,"type":"user","text":"1234","conf":0.3},
        {"t":3.5,"type":"user","text":"one two three four"},{"t":4,"type":"end"}))
    assert r["interrupts"] == [] and r["verified"]

def test_errors():
    r = run_call(["", "# c", "{}", '{"t":"x","type":"connect"}', '{"t":1,"type":"foo"}',
                  '{"t":1,"type":"user"}', '{"t":1,"type":"user","text":"hi"}',
                  '{"t":2,"type":"connect"}', '{"t":1,"type":"connect"}', '{"t":3,"type":"connect"}',
                  '{"t":3,"type":"transfer","status":"busy"}', '{"t":4,"type":"end"}',
                  '{"t":5,"type":"hangup"}', None, "[1]"])
    assert r["errors"] == [(3,"bad_t"),(4,"bad_t"),(5,"bad_type"),(6,"bad_field"),(7,"before_connect"),
        (9,"out_of_order"),(10,"dup_connect"),(11,"stray_transfer"),(13,"after_end"),(14,"bad_json"),(15,"bad_json")]
    summary(r)

def test_caller_hangup_and_transfer_failed():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},{"t":2,"type":"hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":3,"type":"user","text":"1234"},{"t":4,"type":"dtmf","digit":"0"},
        {"t":7,"type":"transfer","status":"failed"},{"t":20,"type":"end"}))
    assert r["outcome"] == "transfer_failed" and r["ended_at"] == 9.0
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":3,"type":"user","text":"1234"},{"t":4,"type":"user","text":"cancel my account"},
        {"t":60,"type":"end"}))
    assert [a.get("to") for a in r["actions"] if a["do"]=="transfer"] == ["retention","front_desk"]
    assert r["outcome"] == "transfer_failed"


# ---- fixes after review -------------------------------------------------
C = {"t": 0, "type": "connect"}
H = {"t": 1, "type": "amd", "result": "human"}
PIN = {"t": 3, "type": "user", "text": "1234"}

def test_huge_ints_do_not_crash():
    r = run_call(['{"t": 1' + '0' * 400 + ', "type": "connect"}', '{"t":1,"type":"end"}'])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"
    r = run_call(L(C, '{"t":1,"type":"user","text":"hi","conf":1' + '0' * 400 + '}', {"t": 2, "type": "end"}))
    assert r["errors"] == [(2, "bad_field")]

def _queue(text):
    r = run_call(L(C, H, PIN, {"t": 6, "type": "user", "text": text}, {"t": 9, "type": "transfer", "status": "answered"},
                   {"t": 30, "type": "end"}))
    return r["transferred_to"], [a.get("prompt") for a in r["actions"]]

def test_menu_context():
    assert _queue("I want to close my account")[0] == "retention"
    assert _queue("not billing, I want to cancel")[0] == "retention"
    q, prompts = _queue("open a new account")
    assert "hours" not in prompts and "retry_menu" in prompts
    assert "hours" in _queue("when do you open")[1]
    assert _queue("billing please")[0] == "billing"

def test_log_end_cuts_a_decided_ending():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"}, {"t": 5, "type": "end"}))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 5.0
    assert [a["do"] for a in r["actions"]] == ["say"]
    r = run_call(L(C, H, PIN, {"t": 3.5, "type": "dtmf", "digit": "3"}, {"t": 4, "type": "user", "text": "no"},
                   {"t": 4.5, "type": "end"}))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 4.5
    # an ending that finishes exactly at the end of the log counts
    r = run_call(L(C, H, PIN, {"t": 3.5, "type": "dtmf", "digit": "3"}, {"t": 4, "type": "user", "text": "no"},
                   {"t": 6, "type": "end"}))
    assert r["outcome"] == "completed" and r["ended_at"] == 6.0

def test_hangup_during_voicemail():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 3, "type": "hangup"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller" and r["ended_at"] == 3.0

def test_transfer_status_after_hangup_is_stray():
    r = run_call(L(C, H, PIN, {"t": 3.5, "type": "dtmf", "digit": "1"}, {"t": 6, "type": "hangup"},
                   {"t": 7, "type": "transfer", "status": "answered"}, {"t": 8, "type": "end"}))
    assert r["outcome"] == "abandoned" and r["errors"] == [(6, "stray_transfer")]

def test_uh_huh_is_filler():
    r = run_call(L(C, H, {"t": 1.5, "type": "user", "text": "uh huh"}, {"t": 3.5, "type": "user", "text": "1234"},
                   {"t": 4, "type": "end"}))
    assert r["interrupts"] == [] and r["verified"] and r["retries"] == 0

def test_detect_edges():
    r = run_call(L(C, {"t": 0.5, "type": "user", "text": ""}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(L(C, {"t": 1, "type": "beep"}, {"t": 1.5, "type": "amd", "result": "machine"}, {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 1.5, "do": "say", "prompt": "voicemail"} and r["ended_at"] == 13.5

def test_summary_wide_times():
    r = run_call(L(C, {"t": 100, "type": "amd", "result": "human"}, {"t": 101, "type": "hangup"}), amd_timeout=200)
    lines = summary(r).splitlines()
    assert lines[4] == "      t  action    detail"
    assert lines[5] == "100.000  say       greet_verify"

def test_unhashable_fields_are_bad_field():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": {}}, {"t": 2, "type": "transfer", "status": []},
                   {"t": 3, "type": "end"}))
    assert r["errors"] == [(2, "bad_field"), (3, "bad_field")]
