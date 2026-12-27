import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXPECTED = """CALL SUMMARY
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
              {"t": 2.5, "type": "user", "text": "1 2 3 4"}, "{oops",
              {"t": 3.5, "type": "user", "text": "billing please"},
              {"t": 6.0, "type": "transfer", "status": "failed"},
              {"t": 9.0, "type": "transfer", "status": "answered"}, {"t": 10, "type": "end"})
    r = run_call(lines)
    assert summary(r) == EXPECTED
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 20, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"

def test_silence_handoff():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "unknown"
    assert [a.get("prompt", a.get("to")) for a in r["actions"]] == \
        ["greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"]
    assert r["retries"] == 2 and r["outcome"] == "incomplete"

def test_verify_failed_and_fillers():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 1.0, "type": "user", "text": "uh"},
                   {"t": 1.2, "type": "user", "text": "1111", "conf": 0.3},
                   *[{"t": 3 + i, "type": "dtmf", "digit": "9"} for i in range(4)],
                   {"t": 8, "type": "user", "text": "one one one one"},
                   {"t": 9, "type": "user", "text": "2222"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 11.0
    assert r["interrupts"] == [{"t": 9.0, "prompt": "retry_verify"}]

def test_errors():
    lines = ["", "# c", "[1]", '{"t":"x","type":"connect"}', '{"t":1,"type":"zap"}',
             '{"t":1,"type":"amd"}', '{"t":0,"type":"amd","result":"human"}',
             '{"t":0,"type":"connect"}', '{"t":0,"type":"connect"}',
             '{"t":0.5,"type":"transfer","status":"busy"}', '{"t":0.6,"type":"hangup"}',
             '{"t":0.2,"type":"beep"}', '{"t":1,"type":"end"}', '{"t":2,"type":"beep"}']
    r = run_call(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
                           (7, "before_connect"), (9, "dup_connect"), (10, "stray_transfer"),
                           (12, "out_of_order"), (14, "after_end")]
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    assert run_call([])["outcome"] == "no_answer"
    run_call([None, 5, "{}", '{"t": 1e999, "type": "end"}', "NaN"])

def test_hours_completed():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 1, "type": "dtmf", "digit": "1"}, {"t": 1.1, "type": "dtmf", "digit": "2"},
                   {"t": 1.2, "type": "dtmf", "digit": "3"}, {"t": 1.3, "type": "dtmf", "digit": "4"},
                   {"t": 4, "type": "dtmf", "digit": "3"}, {"t": 7, "type": "user", "text": "no thanks"},
                   {"t": 20, "type": "end"}))
    assert r["outcome"] == "completed" and r["verified"]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["actions"][-1] == {"t": 9.0, "do": "hangup"}
    assert len(r["interrupts"]) == 1

PIN = [{"t": 1.0 + i / 10, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]

def test_silence_after_hours_reprompts():
    # Fix 1: silence after `hours` re-prompts and counts a retry, then hands off.
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 1.0, "type": "user", "text": "1234"},
                   {"t": 1.5, "type": "dtmf", "digit": "3"}, {"t": 60, "type": "end"}))
    seq = [(a["t"], a.get("prompt", a.get("to", a["do"]))) for a in r["actions"]]
    assert seq[:4] == [(0.5, "greet_verify"), (1.0, "menu"), (1.5, "hours"), (8.5, "retry_menu")]
    assert (22.5, "transfer_notice") in seq and (24.5, "front_desk") in seq
    assert "goodbye" not in [p for _, p in seq]
    assert r["retries"] == 2

def test_failed_front_desk_transfer_tries_front_desk_once():
    # Fix 2: a failed transfer to front_desk gets one more try at front_desk.
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   *PIN, {"t": 1.5, "type": "dtmf", "digit": "0"},
                   {"t": 4.0, "type": "transfer", "status": "busy"},
                   {"t": 5.0, "type": "transfer", "status": "failed"}, {"t": 30, "type": "end"}))
    tr = [a for a in r["actions"] if a["do"] == "transfer"]
    assert tr == [{"t": 3.5, "do": "transfer", "to": "front_desk"},
                  {"t": 4.0, "do": "transfer", "to": "front_desk"}]
    assert r["outcome"] == "transfer_failed"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   *PIN, {"t": 1.5, "type": "dtmf", "digit": "0"},
                   {"t": 4.0, "type": "transfer", "status": "busy"},
                   {"t": 5.0, "type": "transfer", "status": "answered"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"

def test_billing_fallback_only_once():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   *PIN, {"t": 1.5, "type": "dtmf", "digit": "1"},
                   {"t": 4.0, "type": "transfer", "status": "busy"},
                   {"t": 5.0, "type": "transfer", "status": "busy"}, {"t": 30, "type": "end"}))
    assert [a["to"] for a in r["actions"] if a["do"] == "transfer"] == ["billing", "front_desk"]
    assert r["outcome"] == "transfer_failed"
