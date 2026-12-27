import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L({"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
            {"t": 2.5, "type": "user", "text": "1 2 3 4"}, "{oops",
            {"t": 3.5, "type": "user", "text": "billing please"},
            {"t": 6.0, "type": "transfer", "status": "busy"},
            {"t": 9.0, "type": "transfer", "status": "answered"}, {"t": 10, "type": "end"})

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
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}, {"t": 3.5, "prompt": "menu"}]

def test_voicemail_left():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 4, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0 and r["hung_up_by"] == "agent"
    assert r["steps"] == ["detect", "vm"]

def test_voicemail_skipped():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"
    assert r["actions"] == [{"t": 1.0, "do": "hangup"}]

def test_no_answer_and_errors():
    r = run_call(L({"t": 1, "type": "user", "text": "hi"}, "", "# c", {"t": "x", "type": "end"},
                   {"t": 2, "type": "nope"}, {"t": 2, "type": "amd", "result": "x"},
                   {"t": 3, "type": "end"}, {"t": 4, "type": "connect"}))
    assert r["outcome"] == "no_answer"
    assert r["errors"] == [(1, "before_connect"), (4, "bad_t"), (5, "bad_type"),
                           (6, "bad_field"), (8, "after_end")]

def test_verify_failed_and_silence_handoff():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 11.0 and r["retries"] == 2
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 60, "type": "end"}))
    # amd timeout 3 -> greet; silence 3+2+5=10 retry; 17 retry; 24 handoff notice; 26 transfer
    says = [(a["t"], a.get("prompt") or a.get("to")) for a in r["actions"]]
    assert says == [(3.0, "greet_verify"), (10.0, "retry_verify"), (17.0, "retry_verify"),
                    (24.0, "transfer_notice"), (26.0, "front_desk"), (46.0, "transfer_failed"),
                    (48.0, None)]
    assert r["outcome"] == "transfer_failed" and r["amd"] == "unknown"

def test_hours_then_done_filler_and_dtmf():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 1.5, "type": "user", "text": "uh"},
                   {"t": 1.6, "type": "user", "text": "one two", "conf": 0.3},
                   *[{"t": 3.1 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 4, "type": "dtmf", "digit": "3"},
                   {"t": 7, "type": "user", "text": "no that's all"},
                   {"t": 8, "type": "transfer", "status": "answered"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "completed" and r["ended_at"] == 9.0
    assert r["interrupts"] == [{"t": 4.0, "prompt": "menu"}]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["errors"] == [(11, "stray_transfer")]
    print(summary(r))

def test_abandoned_and_incomplete_never_crash():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 1.0
    for junk in [[], [None, 5, "[]", "null", '{"t": NaN, "type": "end"}'], "x\ny"]:
        run_call(junk); summary(run_call(junk))
