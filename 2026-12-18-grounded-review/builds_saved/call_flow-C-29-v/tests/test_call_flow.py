import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L({"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
            {"t": 2.5, "type": "user", "text": "1234"}, "{not json",
            {"t": 3.5, "type": "user", "text": "billing please"},
            {"t": 6.0, "type": "transfer", "status": "failed"},
            {"t": 9.0, "type": "transfer", "status": "answered"}, {"t": 12, "type": "end"})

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

def test_voicemail_left_and_skipped():
    log = L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
            {"t": 2, "type": "beep"}, {"t": 30, "type": "end"})
    r = run_call(log)
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0 and r["hung_up_by"] == "agent"
    assert r["actions"] == [{"t": 2.0, "do": "say", "prompt": "voicemail"}, {"t": 14.0, "do": "hangup"}]
    r = run_call(log, leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"}, {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}

def test_amd_timeout_and_speech_first():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 4, "type": "end"}))
    assert r["amd"] == "unknown" and r["actions"][0]["t"] == 3.0 and r["outcome"] == "incomplete"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"}, {"t": 1, "type": "end"}))
    assert r["amd"] == "human" and r["actions"][0] == {"t": 0.5, "do": "say", "prompt": "greet_verify"}

def test_verify_failed_and_dtmf_pin():
    log = L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
            {"t": 4, "type": "user", "text": "1111"}, {"t": 7, "type": "user", "text": "two two two two"},
            {"t": 10, "type": "user", "text": "9999"}, {"t": 20, "type": "end"})
    r = run_call(log)
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 12.0 and r["retries"] == 0
    log = L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
            *[{"t": 3 + i * 0.5, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
            {"t": 6, "type": "dtmf", "digit": "3"}, {"t": 8, "type": "user", "text": "no thanks"},
            {"t": 20, "type": "end"})
    r = run_call(log)
    assert r["verified"] and r["outcome"] == "completed" and r["steps"][-1] == "anything_else"
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "menu", "hours", "goodbye", None]

def test_silence_retries_then_handoff():
    log = L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}, {"t": 100, "type": "end"})
    r = run_call(log)
    # greet 1-3, silence 8 -> retry 8-10, 15 -> retry, 22 -> handoff notice, transfer 24,
    # timeout 44: front_desk itself failed, so no second front_desk try -> transfer_failed
    prompts = [(a["t"], a["do"], a.get("prompt") or a.get("to")) for a in r["actions"]]
    assert prompts == [(1.0, "say", "greet_verify"), (8.0, "say", "retry_verify"), (15.0, "say", "retry_verify"),
                       (22.0, "say", "transfer_notice"), (24.0, "transfer", "front_desk"),
                       (44.0, "say", "transfer_failed"), (46.0, "hangup", None)]
    assert r["outcome"] == "transfer_failed" and r["retries"] == 2

def test_fillers_low_conf_not_interrupt():
    log = L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
            {"t": 1.5, "type": "user", "text": "uh"}, {"t": 2, "type": "user", "text": "1234", "conf": 0.3},
            {"t": 2.5, "type": "user", "text": "Ok."}, {"t": 4, "type": "hangup"}, {"t": 5, "type": "end"})
    r = run_call(log)
    assert r["interrupts"] == [] and r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"

def test_errors():
    log = ["", "# c", "[1]", json.dumps({"t": "x", "type": "user"}), json.dumps({"t": 0, "type": "beep"}),
           json.dumps({"t": 1, "type": "zz"}), json.dumps({"t": 1, "type": "connect"}),
           json.dumps({"t": 0.5, "type": "amd", "result": "human"}), json.dumps({"t": 2, "type": "connect"}),
           json.dumps({"t": 2, "type": "amd", "result": "robot"}), json.dumps({"t": 2.1, "type": "transfer", "status": "busy"}),
           json.dumps({"t": 50, "type": "end"}), json.dumps({"t": 60, "type": "user", "text": "hi"}), None]
    r = run_call(log)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "before_connect"), (6, "bad_type"),
                           (8, "out_of_order"), (9, "dup_connect"), (10, "bad_field"),
                           (11, "stray_transfer"), (13, "after_end"), (14, "bad_json")]

def test_no_answer():
    r = run_call(L({"t": 5, "type": "end"}))
    assert r["outcome"] == "no_answer" and r["steps"] == []
    assert run_call([])["outcome"] == "no_answer"
    summary(run_call([]))
