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


# ----- regression tests for REVIEW.md findings (fixer) -----
C = {"t": 0, "type": "connect"}
H = {"t": 0.5, "type": "amd", "result": "human"}

def u(t, text, **kw):
    d = {"t": t, "type": "user", "text": text}
    d.update(kw)
    return d

def k(t, d):
    return {"t": t, "type": "dtmf", "digit": d}

def E(t):
    return {"t": t, "type": "end"}

def prompts(r):
    return [a.get("prompt") or a.get("to") or a["do"] for a in r["actions"]]

def test_f1_huge_ints_do_not_crash():
    big = "1" + "0" * 400
    assert run_call(['{"t": %s, "type": "connect"}' % big])["errors"] == [(1, "bad_t")]
    r = run_call(L(C, H) + ['{"t": 1, "type": "user", "text": "1234", "conf": %s}' % big])
    assert r["errors"] == [(3, "bad_field")]

def test_f2_oh_is_zero_only_inside_digits():
    r = run_call(L(C, H, u(3, "oh my pin is 1234"), E(30)))
    assert r["verified"] and prompts(r)[:2] == ["greet_verify", "menu"]
    r = run_call(L(C, H, u(3, "1234"), u(6, "oh I am not sure"), E(7)))
    assert prompts(r) == ["greet_verify", "menu", "retry_menu"]
    assert run_call(L(C, H, u(3, "one oh two three"), E(5)), pin="1023")["verified"]

def test_f3_stray_number_is_no_match_not_wrong_pin():
    r = run_call(L(C, H, u(3, "I have 2 questions"), u(6, "1 2 3"), u(9, "one two three four"), E(11)))
    assert r["verified"] and prompts(r) == ["greet_verify", "retry_verify", "retry_verify", "menu"]

def test_f4_end_at_deadline_fires_timer():
    r = run_call(L(C, {"t": 0.5, "type": "amd", "result": "machine"}, {"t": 1, "type": "beep"}, E(13)))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 13.0
    assert r["actions"][-1] == {"t": 13.0, "do": "hangup"}

def test_f5_silence_after_hours_reprompts():
    r = run_call(L(C, H, u(3, "1234"), k(6, "3"), E(30)))
    assert prompts(r)[:5] == ["greet_verify", "menu", "hours", "retry_menu", "retry_menu"]
    assert r["actions"][3]["t"] == 13.0  # hours 6-8, no_input 5

def test_f9_filler_does_not_decide_detection():
    r = run_call(L(C, u(0.5, "uh"), {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "beep"}, E(20)))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"

def test_f10_key_during_detection_is_kept():
    r = run_call(L(C, k(0.2, "1"), k(0.4, "2"), k(0.6, "3"), k(0.8, "4"), E(4)))
    assert r["amd"] == "human" and r["verified"]

def test_f17_summary_tolerates_junk():
    s = summary({"actions": [None, {"t": "x", "do": "say", "prompt": "p"}], "errors": [5],
                 "interrupts": 3, "retries": "z", "ended_at": "q"})
    assert s.startswith("CALL SUMMARY")
