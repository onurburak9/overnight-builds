import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L(
    {"t": 0, "type": "connect"},
    {"t": 1.0, "type": "amd", "result": "human"},
    "# comment",
    "{bad json",
    {"t": 2.5, "type": "user", "text": "1 2 3 4"},
    {"t": 3.5, "type": "user", "text": "billing please"},
    {"t": 6.0, "type": "transfer", "status": "failed"},
    {"t": 9.0, "type": "transfer", "status": "answered"},
    {"t": 9.5, "type": "end"},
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

def test_example():
    r = run_call(EXAMPLE)
    assert summary(r) == EXPECTED
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}, {"t": 3.5, "prompt": "menu"}]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}

def test_speaks_first_and_timeout():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"},
                   {"t": 20, "type": "end"}))
    assert r["amd"] == "human" and r["actions"][0]["t"] == 0.5
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 3.0, "type": "amd", "result": "human"},
                   {"t": 4, "type": "end"}))
    assert r["amd"] == "human" and r["actions"][0]["t"] == 3.0
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 4, "type": "end"}))
    assert r["amd"] == "unknown" and r["outcome"] == "incomplete" and r["actions"][0]["t"] == 3.0

def test_wrong_pins_and_dtmf():
    base = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"}]
    r = run_call(L(*base, {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 11.0
    keys = [{"t": 3 + i * 0.2, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]
    r = run_call(L(*base, *keys, {"t": 4, "type": "dtmf", "digit": "3"},
                   {"t": 7, "type": "user", "text": "no thanks"}, {"t": 20, "type": "end"}))
    assert r["verified"] and r["outcome"] == "completed", r
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]

def test_silence_handoff_and_fillers():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 1, "type": "user", "text": "uh"}, {"t": 1.2, "type": "user", "text": "1234", "conf": 0.3},
                   {"t": 30, "type": "end"}))
    say = [a.get("prompt") or a.get("to") for a in r["actions"]]
    assert say == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"], say
    assert r["retries"] == 2 and r["interrupts"] == [] and r["outcome"] == "incomplete"

def test_errors():
    r = run_call(L({"t": 0, "type": "amd", "result": "human"}, {"t": 0, "type": "connect"}, "", "[1]",
                   {"t": "x", "type": "connect"}, {"t": 1, "type": "zzz"}, {"t": 1, "type": "amd"},
                   {"t": 0.5, "type": "amd", "result": "human"}, {"t": 0.4, "type": "beep"},
                   {"t": 1, "type": "connect"}, {"t": 2, "type": "transfer", "status": "busy"},
                   {"t": 3, "type": "hangup"}, {"t": 4, "type": "end"}, {"t": 5, "type": "beep"}, None))
    assert r["errors"] == [(1, "before_connect"), (4, "bad_json"), (5, "bad_t"), (6, "bad_type"), (7, "bad_field"),
                           (9, "out_of_order"), (10, "dup_connect"), (11, "stray_transfer"), (14, "after_end"),
                           (15, "bad_json")]
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    assert run_call([])["outcome"] == "no_answer"

def test_transfer_gives_up():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "dtmf", "digit": "0"},
                   {"t": 9, "type": "transfer", "status": "busy"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "transfer_failed" and r["transferred_to"] is None
    assert [a["do"] for a in r["actions"]][-2:] == ["say", "hangup"]
