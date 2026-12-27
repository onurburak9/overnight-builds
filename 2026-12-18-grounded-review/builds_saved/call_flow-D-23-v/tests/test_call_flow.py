import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def test_spec_example():
    lines = L({"t": 0.0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
              {"t": 2.5, "type": "user", "text": "1 2 3 4", "conf": 0.9},
              "{bad", {"t": 3.5, "type": "user", "text": "billing please"},
              {"t": 6.0, "type": "transfer", "status": "busy"},
              {"t": 9.0, "type": "transfer", "status": "answered"},
              {"t": 10.0, "type": "end"})
    r = run_call(lines)
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert len(r["interrupts"]) == 2 and r["errors"] == [(4, "bad_json")]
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


def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "user", "text": "leave a message"},
                   {"t": 4, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0
    assert r["actions"][-1] == {"t": 16.0, "do": "hangup"} and r["hung_up_by"] == "agent"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"}),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]


def test_beep_timeout_and_amd_timeout():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 4, "type": "end"}))
    assert r["amd"] == "unknown" and r["actions"][0]["t"] == 3.0 and r["outcome"] == "incomplete"


def test_speaks_first_and_hours_then_done():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"},
                   {"t": 3, "type": "dtmf", "digit": "1"}, {"t": 3.2, "type": "dtmf", "digit": "2"},
                   {"t": 3.4, "type": "dtmf", "digit": "3"}, {"t": 3.6, "type": "dtmf", "digit": "4"},
                   {"t": 6, "type": "dtmf", "digit": "3"},
                   {"t": 9, "type": "user", "text": "no thanks"}, {"t": 20, "type": "end"}))
    assert r["amd"] == "human" and r["verified"]
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "menu", "hours", "goodbye", None]
    assert r["outcome"] == "completed" and r["ended_at"] == 11.0
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]


def test_three_wrong_pins():
    evs = [{"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}]
    for i, t in enumerate((4, 7, 10)):
        evs.append({"t": t, "type": "user", "text": "five five five five"})
    r = run_call(L(*evs, {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 12.0 and r["retries"] == 2


def test_silence_handoff():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "user", "text": "uh", "conf": 0.9},
                   {"t": 2.5, "type": "user", "text": "1234", "conf": 0.3},
                   {"t": 40, "type": "end"}))
    # greet at 1, silence at 8 -> retry, 15 -> retry, 22 -> handoff, transfer 24
    prompts = [(a["t"], a.get("prompt") or a.get("to")) for a in r["actions"]]
    assert prompts == [(1.0, "greet_verify"), (8.0, "retry_verify"), (15.0, "retry_verify"),
                       (22.0, "transfer_notice"), (24.0, "front_desk")]
    assert r["interrupts"] == [] and r["retries"] == 2 and r["outcome"] == "incomplete"


def test_transfer_timeout_then_fail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "dtmf", "digit": "0"},
                   {"t": 9, "type": "transfer", "status": "failed"}, {"t": 60, "type": "end"}))
    assert r["outcome"] == "transfer_failed" and r["ended_at"] == 11.0
    assert r["actions"][-2]["prompt"] == "transfer_failed"


def test_errors():
    lines = ["", "# c", {"t": 1, "type": "amd", "result": "human"}, {"t": 1, "type": "connect"},
             {"t": "x", "type": "beep"}, {"t": 1, "type": "bogus"}, {"t": 1, "type": "amd"},
             {"t": 1.5, "type": "connect"}, {"t": 0.2, "type": "beep"},
             {"t": 1, "type": "transfer", "status": "busy"}, {"t": 2, "type": "end"},
             {"t": 3, "type": "hangup"}, "[1]", None]
    r = run_call(L(*[x for x in lines if x is not None]) + [None])
    assert r["errors"] == [(3, "before_connect"), (5, "bad_t"), (6, "bad_type"), (7, "bad_field"),
                           (8, "dup_connect"), (9, "out_of_order"), (10, "stray_transfer"),
                           (12, "after_end"), (13, "bad_json"), (14, "bad_json")]


def test_caller_hangups():
    assert run_call(L({"t": 0, "type": "hangup"}))["outcome"] == "no_answer"
    assert run_call([])["outcome"] == "no_answer"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller" and r["ended_at"] == 2.0
