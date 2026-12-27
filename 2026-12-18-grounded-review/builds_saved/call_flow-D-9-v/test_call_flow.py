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
    lines = L({"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
              {"t": 2.5, "type": "user", "text": "1 2 3 4", "conf": 0.9}, "{bad",
              {"t": 3.5, "type": "user", "text": "billing please"},
              {"t": 6.0, "type": "transfer", "status": "busy"},
              {"t": 9.0, "type": "transfer", "status": "answered"},
              {"t": 10, "type": "end"})
    r = run_call(lines)
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["hung_up_by"] is None

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["actions"][-1] == {"t": 15.0, "do": "hangup"} and r["hung_up_by"] == "agent"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 20, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"

def test_errors_and_no_answer():
    r = run_call(["", "# hi", "[1]", '{"t":"x","type":"connect"}', '{"t":1,"type":"zz"}',
                  '{"t":1,"type":"amd","result":"x"}', '{"t":1,"type":"user","text":"hi"}',
                  '{"t":2,"type":"connect"}', '{"t":1,"type":"beep"}', '{"t":3,"type":"connect"}',
                  '{"t":3,"type":"transfer","status":"answered"}', '{"t":4,"type":"end"}',
                  '{"t":5,"type":"beep"}'])
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
                           (7, "before_connect"), (9, "out_of_order"), (10, "dup_connect"),
                           (11, "stray_transfer"), (13, "after_end")]
    assert run_call([])["outcome"] == "no_answer"

def test_verify_failed_and_retries():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["retries"] == 2 and r["amd"] == "human"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 60, "type": "end"}))
    # amd timeout 3 -> greet, silence x3 -> handoff front_desk, 20s timeout -> transfer_failed
    assert [a.get("prompt", a.get("to")) for a in r["actions"]][:5] == [
        "greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"]
    assert r["outcome"] == "transfer_failed" and r["amd"] == "unknown"

def test_hours_dtmf_fillers():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 1.5, "type": "user", "text": "uh"},
                   {"t": 1.6, "type": "user", "text": "four", "conf": 0.2},
                   *[{"t": 2 + i / 10, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 3.5, "type": "dtmf", "digit": "3"},
                   {"t": 6.0, "type": "user", "text": "no thanks"},
                   {"t": 20, "type": "end"}))
    assert r["outcome"] == "completed" and r["verified"]
    assert r["interrupts"] == [{"t": 2.0, "prompt": "greet_verify"}, {"t": 3.5, "prompt": "menu"}]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["actions"][-1] == {"t": 8.0, "do": "hangup"}
    print(summary(r))

def test_abandoned_and_incomplete():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}))
    assert r["outcome"] == "incomplete"
    run_call([None, 5, b'{"t":1}', '{"t": NaN, "type":"end"}', "{}"])

C, H, P = {"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"}, \
    {"t": 2.5, "type": "user", "text": "1234"}

def test_silence_after_hours_reprompts():
    r = run_call(L(C, H, P, {"t": 5.0, "type": "user", "text": "hours"}, {"t": 60, "type": "end"}))
    said = [a.get("prompt", a.get("to")) for a in r["actions"]]
    assert said[2:6] == ["hours", "retry_menu", "retry_menu", "transfer_notice"]
    assert said[6] == "front_desk" and r["retries"] == 2

def test_talk_over_closing_prompts():
    r = run_call(L(C, H, P, {"t": 5.0, "type": "user", "text": "billing"},
                   {"t": 5.5, "type": "user", "text": "wait, actually cancel", "conf": 0.95},
                   {"t": 10, "type": "transfer", "status": "answered"}, {"t": 10, "type": "end"}))
    assert r["interrupts"] == [{"t": 5.5, "prompt": "transfer_notice"}]
    r = run_call(L(C, H, P, {"t": 5.0, "type": "user", "text": "hours"},
                   {"t": 7.5, "type": "user", "text": "no"},
                   {"t": 8.0, "type": "user", "text": "oh wait, billing please"},
                   {"t": 20, "type": "end"}))
    assert r["interrupts"] == [{"t": 8.0, "prompt": "goodbye"}] and r["outcome"] == "completed"
    r = run_call(L(C, H, P, {"t": 5.0, "type": "user", "text": "billing"},
                   {"t": 5.5, "type": "user", "text": "uh"},
                   {"t": 6.0, "type": "user", "text": "cancel", "conf": 0.3},
                   {"t": 10, "type": "end"}))
    assert r["interrupts"] == []
