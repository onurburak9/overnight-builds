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
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
                   {"t": 2.5, "type": "user", "text": "1 2 3 4", "conf": 0.9}, "{oops",
                   {"t": 3.5, "type": "user", "text": "billing please"},
                   {"t": 6.0, "type": "transfer", "status": "failed"},
                   {"t": 9.0, "type": "transfer", "status": "answered"},
                   {"t": 10, "type": "end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "user", "text": "leave a message"}, {"t": 4, "type": "beep"},
                   {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}

def test_verify_fail_and_retries():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["amd"] == "human"
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "retry_verify", "retry_verify", "goodbye", None]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 100, "type": "end"}))
    # greet 1, retry 8, retry 15, handoff 22 -> transfer 24 -> timeout 44 -> transfer_failed
    assert r["retries"] == 2
    assert r["outcome"] == "transfer_failed", r

def test_dtmf_and_menu_hours():
    evs = [{"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}]
    evs += [{"t": 3.5 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]
    evs += [{"t": 4.0, "type": "dtmf", "digit": "3"}, {"t": 6.5, "type": "user", "text": "uh"},
            {"t": 7, "type": "user", "text": "no thanks"}, {"t": 20, "type": "end"}]
    r = run_call(L(*evs))
    assert r["outcome"] == "completed" and r["verified"]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["actions"][-1] == {"t": 9.0, "do": "hangup"}

def test_errors():
    r = run_call(L("", "# c", {"t": 1, "type": "user", "text": "x"}, {"t": 0, "type": "connect"},
                   {"t": 0, "type": "connect"}, {"t": "a", "type": "beep"}, {"t": 1, "type": "zz"},
                   {"t": 1, "type": "amd", "result": "x"}, {"t": 0.5, "type": "transfer", "status": "busy"},
                   {"t": 0.2, "type": "beep"}, {"t": 5, "type": "end"}, {"t": 6, "type": "beep"}, "[1]", 5))
    assert r["errors"] == [(3, "before_connect"), (5, "dup_connect"), (6, "bad_t"), (7, "bad_type"),
                           (8, "bad_field"), (9, "stray_transfer"), (10, "out_of_order"),
                           (12, "after_end"), (13, "bad_json"), (14, "bad_json")]
    assert r["outcome"] == "incomplete"

def test_no_answer_and_garbage():
    assert run_call([])["outcome"] == "no_answer"
    assert run_call(None)["outcome"] == "no_answer"
    summary(run_call(["{]", "null"]))

def test_fix_filler_combinations_do_not_interrupt():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 1.0, "type": "user", "text": "Uh, ok"}, {"t": 1.2, "type": "user", "text": "um okay"},
                   {"t": 3.0, "type": "user", "text": "ok uh"}, {"t": 4.0, "type": "user", "text": "uh huh, ok"},
                   {"t": 6.0, "type": "end"}))
    assert r["interrupts"] == [] and r["retries"] == 0
    assert r["actions"] == [{"t": 0.5, "do": "say", "prompt": "greet_verify"}]
    assert r["outcome"] == "incomplete"
    # real speech mixed with a filler still counts
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 1.0, "type": "user", "text": "uh, 1 2 3 4"}, {"t": 10, "type": "end"}))
    assert r["verified"] and r["interrupts"] == [{"t": 1.0, "prompt": "greet_verify"}]

def test_fix_failed_front_desk_transfer_retried_once():
    evs = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"}]
    evs += [{"t": 1.0 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]
    evs += [{"t": 2.0, "type": "dtmf", "digit": "0"}, {"t": 5.0, "type": "transfer", "status": "busy"},
            {"t": 30, "type": "end"}]
    r = run_call(L(*evs))
    transfers = [a for a in r["actions"] if a["do"] == "transfer"]
    assert transfers == [{"t": 4.0, "do": "transfer", "to": "front_desk"},
                         {"t": 5.0, "do": "transfer", "to": "front_desk"}]
    assert r["outcome"] == "transfer_failed"
    assert r["actions"][-2:] == [{"t": 25.0, "do": "say", "prompt": "transfer_failed"},
                                 {"t": 27.0, "do": "hangup"}]
    # second front_desk try answered
    evs2 = evs[:-1] + [{"t": 8.0, "type": "transfer", "status": "answered"}, {"t": 30, "type": "end"}]
    r = run_call(L(*evs2))
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
    # only one fallback: billing fails, front_desk fails -> give up
    evs3 = evs[:6] + [{"t": 2.0, "type": "dtmf", "digit": "1"}, {"t": 5.0, "type": "transfer", "status": "busy"},
                      {"t": 6.0, "type": "transfer", "status": "failed"}, {"t": 30, "type": "end"}]
    r = run_call(L(*evs3))
    assert [a.get("to") for a in r["actions"] if a["do"] == "transfer"] == ["billing", "front_desk"]
    assert r["outcome"] == "transfer_failed"
