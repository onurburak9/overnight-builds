import json
from call_flow import run_call, summary


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


EXAMPLE = L(
    {"t": 0, "type": "connect"},
    {"t": 1.0, "type": "amd", "result": "human"},
    {"t": 2.5, "type": "user", "text": "1 2 3 4"},
    "{bad",
    {"t": 3.5, "type": "user", "text": "billing please", "conf": 0.9},
    {"t": 6.0, "type": "transfer", "status": "busy"},
    {"t": 9.0, "type": "transfer", "status": "answered"},
    {"t": 10.0, "type": "end"},
)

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


def test_example_summary():
    r = run_call(EXAMPLE)
    assert summary(r) == EXPECTED
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}, {"t": 3.5, "prompt": "menu"}]


def test_voicemail_left():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left"
    assert r["actions"] == [{"t": 2.0, "do": "say", "prompt": "voicemail"}, {"t": 14.0, "do": "hangup"}]
    assert r["hung_up_by"] == "agent" and r["ended_at"] == 14.0


def test_voicemail_skipped():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 20, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"
    assert r["actions"] == [{"t": 1.0, "do": "hangup"}]


def test_amd_timeout_and_silence_handoff():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 60, "type": "end"}))
    prompts = [a.get("prompt") or a.get("to") or a["do"] for a in r["actions"]]
    assert r["amd"] == "unknown"
    assert prompts == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk",
                       "transfer_failed", "hangup"]
    assert r["retries"] == 2
    assert r["outcome"] == "transfer_failed" and r["ended_at"] == 48.0


def test_three_wrong_pins():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 3, "type": "user", "text": "1111"},
                   {"t": 6, "type": "dtmf", "digit": "2"}, {"t": 6.1, "type": "dtmf", "digit": "2"},
                   {"t": 6.2, "type": "dtmf", "digit": "2"}, {"t": 6.3, "type": "dtmf", "digit": "2"},
                   {"t": 9, "type": "user", "text": "nine nine nine nine"},
                   {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed"
    assert r["amd"] == "human"
    assert r["actions"][-2:] == [{"t": 9.0, "do": "say", "prompt": "goodbye"}, {"t": 11.0, "do": "hangup"}]
    assert r["retries"] == 0


def test_hours_completed_and_filler():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 1.5, "type": "user", "text": "uh"},
                   {"t": 1.6, "type": "user", "text": "1234", "conf": 0.3},
                   {"t": 3.5, "type": "user", "text": "one two three four"},
                   {"t": 4, "type": "dtmf", "digit": "3"},
                   {"t": 7, "type": "user", "text": "no thanks"},
                   {"t": 30, "type": "end"}))
    assert r["outcome"] == "completed"
    assert r["interrupts"] == [{"t": 4.0, "prompt": "menu"}]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["hung_up_by"] == "agent" and r["ended_at"] == 9.0


def test_transfer_failed_and_errors():
    r = run_call(L("", "# c", {"t": 1, "type": "amd", "result": "human"},
                   {"t": 0, "type": "connect"}, {"t": 0.1, "type": "connect"},
                   {"t": 0.2, "type": "transfer", "status": "busy"},
                   {"t": 0.05, "type": "beep"}, {"t": "x", "type": "beep"}, {"t": 1, "type": "zz"},
                   {"t": 1, "type": "amd", "result": "robot"}, "[1]",
                   {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "dtmf", "digit": "1"}, {"t": 2.1, "type": "dtmf", "digit": "2"},
                   {"t": 2.2, "type": "dtmf", "digit": "3"}, {"t": 2.3, "type": "dtmf", "digit": "4"},
                   {"t": 3, "type": "dtmf", "digit": "0"},
                   {"t": 6, "type": "transfer", "status": "failed"},
                   {"t": 8.5, "type": "end"}, {"t": 9, "type": "hangup"}))
    assert [c for _, c in r["errors"]] == ["before_connect", "dup_connect", "stray_transfer",
                                          "out_of_order", "bad_t", "bad_type", "bad_field",
                                          "bad_json", "after_end"]
    assert r["errors"][0] == (3, "before_connect")
    assert r["outcome"] == "transfer_failed" and r["transferred_to"] is None
    assert r["ended_at"] == 8.0


def test_abandoned_and_no_answer():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    assert run_call([])["outcome"] == "no_answer"
    assert run_call(L({"t": 3, "type": "end"}))["outcome"] == "no_answer"


def test_never_crashes():
    junk = ["null", "{}", '{"t": NaN, "type": "end"}', '{"t": 1, "type": "user"}',
            '{"t": 1, "type": "user", "text": 5}', '{"t": true, "type": "end"}', "\ufeff", "   "]
    r = run_call(junk)
    assert all(isinstance(e, tuple) for e in r["errors"])
    summary(r)


def test_huge_int_t_and_conf_recorded_not_crash():
    r = run_call(['{"t": ' + '9' * 400 + ', "type": "connect"}'])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"
    r = run_call(['{"t":0,"type":"connect"}',
                  '{"t":1,"type":"user","text":"hi","conf":' + '9' * 400 + '}'])
    assert r["errors"] == [(2, "bad_field")]


def test_silence_after_hours_reprompts_then_handoff():
    evs = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"}]
    evs += [{"t": 1.0 + i / 10, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]
    evs += [{"t": 2.0, "type": "dtmf", "digit": "3"}, {"t": 60, "type": "end"}]
    r = run_call(L(*evs))
    says = [(a["t"], a.get("prompt") or a.get("to") or a["do"]) for a in r["actions"]]
    assert says[2:6] == [(2.0, "hours"), (9.0, "retry_menu"), (16.0, "retry_menu"),
                         (23.0, "transfer_notice")]
    assert r["retries"] == 2
