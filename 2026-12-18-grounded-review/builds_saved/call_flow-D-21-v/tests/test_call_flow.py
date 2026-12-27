import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example_summary():
    lines = L({"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
              {"t": 2.5, "type": "user", "text": "1 2 3 4"}, "{bad",
              {"t": 3.5, "type": "user", "text": "billing please"},
              {"t": 6.0, "type": "transfer", "status": "busy"},
              {"t": 9.0, "type": "transfer", "status": "answered"},
              {"t": 9.0, "type": "end"})
    r = run_call(lines)
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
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
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]

def test_no_answer():
    r = run_call(L({"t": 5, "type": "end"}))
    assert r["outcome"] == "no_answer" and r["ended_at"] == 5.0
    assert run_call([])["outcome"] == "no_answer"

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0 and r["hung_up_by"] == "agent"
    assert r["actions"] == [{"t": 3.0, "do": "say", "prompt": "voicemail"}, {"t": 15.0, "do": "hangup"}]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 20, "type": "end"}))
    assert r["actions"][0]["t"] == 6.0
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["steps"] == ["detect", "vm"]

def test_speak_first_and_timeout():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"},
                   {"t": 30, "type": "end"}))
    assert r["amd"] == "human" and r["actions"][0] == {"t": 0.5, "do": "say", "prompt": "greet_verify"}
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "unknown" and r["actions"][0]["t"] == 3.0
    # silence -> 2 retries -> front_desk
    p = [a.get("prompt") or a.get("to") for a in r["actions"]]
    assert p == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"]
    assert r["retries"] == 2

def test_wrong_pins_and_dtmf():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "one two"},
                   {"t": 9, "type": "dtmf", "digit": "9"}, {"t": 9.5, "type": "dtmf", "digit": "9"},
                   {"t": 10, "type": "dtmf", "digit": "9"}, {"t": 10.5, "type": "dtmf", "digit": "9"},
                   {"t": 20, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["hung_up_by"] == "agent" and r["ended_at"] == 12.5

def test_hours_then_no_and_filler():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"},
                   {"t": 1, "type": "dtmf", "digit": "1"}, {"t": 1.2, "type": "dtmf", "digit": "2"},
                   {"t": 1.4, "type": "dtmf", "digit": "3"}, {"t": 1.6, "type": "dtmf", "digit": "4"},
                   {"t": 2, "type": "user", "text": "uh"}, {"t": 2.2, "type": "user", "text": "hours", "conf": 0.3},
                   {"t": 3, "type": "dtmf", "digit": "3"}, {"t": 6, "type": "user", "text": "no thanks"},
                   {"t": 30, "type": "end"}))
    assert r["outcome"] == "completed" and r["interrupts"] == [{"t": 1.0, "prompt": "greet_verify"}, {"t": 3.0, "prompt": "menu"}]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]

def test_errors():
    lines = ["", "# c", "nope", '{"type":"connect"}', '{"t":"x","type":"connect"}',
             '{"t":1,"type":"zzz"}', '{"t":1,"type":"amd","result":"cat"}',
             '{"t":1,"type":"amd","result":"human"}', '{"t":2,"type":"connect"}',
             '{"t":1,"type":"connect"}', '{"t":3,"type":"connect"}', '{"t":4,"type":"transfer","status":"busy"}',
             '{"t":2,"type":"user","text":"x"}', '{"t":40,"type":"end"}', '{"t":41,"type":"end"}', '[1]']
    r = run_call(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_t"), (6, "bad_type"), (7, "bad_field"),
                           (8, "before_connect"), (10, "out_of_order"), (11, "dup_connect"), (12, "stray_transfer"),
                           (13, "out_of_order"), (15, "after_end"), (16, "bad_json")]

def test_caller_hangup():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller" and r["ended_at"] == 1.0

def test_summary_empty():
    out = summary(run_call(["garbage", None]))
    assert out.splitlines()[1] == "outcome: no_answer"
    assert summary({}).startswith("CALL SUMMARY")


def test_silence_after_hours_reprompts_then_hands_off():
    import json as _j
    from call_flow import run_call as _rc
    log = [_j.dumps(e) for e in [
        {"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
        {"t": 1, "type": "dtmf", "digit": "1"}, {"t": 1.1, "type": "dtmf", "digit": "2"},
        {"t": 1.2, "type": "dtmf", "digit": "3"}, {"t": 1.3, "type": "dtmf", "digit": "4"},
        {"t": 2, "type": "dtmf", "digit": "3"}, {"t": 60, "type": "end"}]]
    r = _rc(log)
    says = [(a["t"], a["prompt"]) for a in r["actions"] if a["do"] == "say"]
    assert says[:4] == [(0.5, "greet_verify"), (1.3, "menu"), (2.0, "hours"), (9.0, "retry_menu")]
    assert ("goodbye" not in [p for _, p in says])
    assert r["retries"] >= 1
    assert {"t": 25.0, "do": "transfer", "to": "front_desk"} in r["actions"]
    assert r["outcome"] == "transfer_failed"
