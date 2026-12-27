import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def says(r):
    return [(a["t"], a.get("prompt") or a.get("to") or a["do"]) for a in r["actions"]]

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
                   {"t": 2.5, "type": "user", "text": "1 2 3 4"}, "{oops",
                   {"t": 3.5, "type": "user", "text": "billing please"},
                   {"t": 6.0, "type": "transfer", "status": "busy"},
                   {"t": 9.0, "type": "transfer", "status": "answered"},
                   {"t": 10, "type": "end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}, {"t": 3.5, "prompt": "menu"}]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0 and r["hung_up_by"] == "agent"
    assert says(r) == [(2.0, "voicemail"), (14.0, "hangup")]

def test_voicemail_beep_timeout_and_skip():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"}, {"t": 30, "type": "end"}))
    assert says(r)[0] == (6.0, "voicemail") and r["outcome"] == "voicemail_left"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"}, {"t": 30, "type": "end"}),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and says(r) == [(1.0, "hangup")]

def test_amd_timeout_and_speak_first():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 4, "type": "end"}))
    assert r["amd"] == "unknown" and says(r) == [(3.0, "greet_verify")] and r["outcome"] == "incomplete"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"}, {"t": 1, "type": "end"}))
    assert r["amd"] == "human" and says(r) == [(0.5, "greet_verify")]

def test_silence_handoff():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 100, "type": "end"}))
    # greet 1 (ends 3), retry at 8 (ends 10), retry at 15, handoff at 22, transfer 24, timeout 44 -> failed
    assert says(r)[:5] == [(1.0, "greet_verify"), (8.0, "retry_verify"), (15.0, "retry_verify"),
                           (22.0, "transfer_notice"), (24.0, "front_desk")]
    assert r["retries"] == 2
    assert r["outcome"] == "transfer_failed" and r["hung_up_by"] == "agent"

def test_wrong_pins_and_dtmf():
    ev = [{"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}]
    for i, t in enumerate([4, 7, 10]):
        ev.append({"t": t, "type": "user", "text": "9999"})
    ev.append({"t": 30, "type": "end"})
    r = run_call(L(*ev))
    assert r["outcome"] == "verify_failed" and says(r)[-2:] == [(10.0, "goodbye"), (12.0, "hangup")]
    r = run_call(L(ev[0], ev[1], *[{"t": 3 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 4, "type": "dtmf", "digit": "3"}, {"t": 7, "type": "user", "text": "no thanks"},
                   {"t": 20, "type": "end"}))
    assert r["verified"] and r["outcome"] == "completed"
    assert [s for _, s in says(r)] == ["greet_verify", "menu", "hours", "goodbye", "hangup"]

def test_fillers_and_low_conf():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 1.5, "type": "user", "text": "uh"}, {"t": 1.6, "type": "user", "text": "1234", "conf": 0.3},
                   {"t": 2.0, "type": "user", "text": "Ok."}, {"t": 5, "type": "end"}))
    assert r["interrupts"] == [] and says(r) == [(1.0, "greet_verify")]

def test_errors():
    r = run_call(["", "# c", "{\"t\":1,\"type\":\"user\",\"text\":\"hi\"}", "[1]", "{\"type\":\"connect\"}",
                  "{\"t\":0,\"type\":\"zzz\"}", "{\"t\":2,\"type\":\"connect\"}", "{\"t\":1,\"type\":\"beep\"}",
                  "{\"t\":3,\"type\":\"connect\"}", "{\"t\":3,\"type\":\"amd\",\"result\":\"x\"}",
                  "{\"t\":3,\"type\":\"transfer\",\"status\":\"answered\"}", "{\"t\":4,\"type\":\"end\"}",
                  "{\"t\":5,\"type\":\"beep\"}", "not json"])
    assert r["errors"] == [(3, "before_connect"), (4, "bad_json"), (5, "bad_t"), (6, "bad_type"),
                           (8, "out_of_order"), (9, "dup_connect"), (10, "bad_field"), (11, "stray_transfer"),
                           (13, "after_end"), (14, "bad_json")]
    assert r["outcome"] == "incomplete"

def test_no_answer_and_abandon():
    assert run_call(L({"t": 5, "type": "end"}))["outcome"] == "no_answer"
    assert run_call([])["outcome"] == "no_answer"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}, {"t": 2, "type": "hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller" and r["ended_at"] == 2.0

def test_garbage_never_crashes():
    for junk in [None, 5, ["{\"t\":1e400,\"type\":\"end\"}", "NaN", "{\"t\":NaN}", "[" * 100000, b"\xff"]]:
        try:
            r = run_call(junk) if junk is not None else run_call([])
        except TypeError:
            if junk == 5:
                continue
            raise
        summary(r)

def test_huge_int_t_or_conf_is_an_error_not_a_crash():
    r = run_call(['{"t": 1' + '0' * 400 + ', "type": "connect"}'])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"user","text":"hi","conf":1' + '0' * 400 + '}'])
    assert r["errors"] == [(2, "bad_field")]
    summary(r)

def test_silence_after_hours_reprompts_then_hands_off():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   *[{"t": 2 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 3, "type": "dtmf", "digit": "3"}, {"t": 60, "type": "end"}))
    # hours 3 (ends 5), retry_menu 10, retry_menu 17, handoff 24
    assert says(r)[2:6] == [(3.0, "hours"), (10.0, "retry_menu"), (17.0, "retry_menu"), (24.0, "transfer_notice")]
    assert r["retries"] == 2 and r["steps"][-2:] == ["anything_else", "transfer"]
