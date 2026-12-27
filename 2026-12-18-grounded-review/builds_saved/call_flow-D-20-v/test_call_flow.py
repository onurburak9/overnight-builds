import json
from call_flow import run_call, summary


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def says(r):
    return [a.get("prompt", a.get("to", a["do"])) for a in r["actions"]]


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
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2.5, "type": "user", "text": "1 2 3 4", "conf": 0.9}, "{oops",
                   {"t": 3.5, "type": "user", "text": "billing please"},
                   {"t": 6.0, "type": "transfer", "status": "busy"},
                   {"t": 9.0, "type": "transfer", "status": "answered"},
                   {"t": 10, "type": "end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]


def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["hung_up_by"] == "agent" and r["steps"] == ["detect", "vm"]


def test_voicemail_skip_and_beep_timeout():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}


def test_amd_timeout_and_speak_first():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 20, "type": "end"}))
    assert r["amd"] == "unknown" and r["actions"][0]["t"] == 3.0
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 20, "type": "end"}))
    assert r["amd"] == "human" and r["actions"][0]["t"] == 0.5


def test_hours_completed_and_retries():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"},
                   {"t": 3, "type": "dtmf", "digit": "1"}, {"t": 3.1, "type": "dtmf", "digit": "2"},
                   {"t": 3.2, "type": "dtmf", "digit": "3"}, {"t": 3.3, "type": "dtmf", "digit": "4"},
                   {"t": 3.5, "type": "user", "text": "uh"},
                   {"t": 4.0, "type": "user", "text": "hours", "conf": 0.3},
                   # menu ends 5.3, no_input to 10.3 -> retry_menu at 10.3
                   {"t": 13.0, "type": "dtmf", "digit": "3"},
                   {"t": 16.0, "type": "user", "text": "no thanks"},
                   {"t": 30, "type": "end"}))
    assert says(r) == ["greet_verify", "menu", "retry_menu", "hours", "goodbye", "hangup"]
    assert r["outcome"] == "completed" and r["retries"] == 1 and r["ended_at"] == 18.0
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]


def test_verify_failed_and_silence_handoff():
    ev = [{"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"}]
    for i, t in enumerate((3, 6, 9)):
        ev.append({"t": t, "type": "user", "text": "9999"})
    ev.append({"t": 30, "type": "end"})
    r = run_call(L(*ev))
    assert says(r) == ["greet_verify", "retry_verify", "retry_verify", "goodbye", "hangup"]
    assert r["outcome"] == "verify_failed"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "1234"}, {"t": 60, "type": "end"}))
    assert says(r)[2:] == ["retry_menu", "retry_menu", "transfer_notice", "front_desk",
                           "transfer_failed", "hangup"]
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed"  # front_desk timed out


def test_errors():
    r = run_call(["", "# c", '{"t": 0, "type": "user", "text": "x"}', '{"t": 0, "type": "connect"}',
                  '{"t": "a", "type": "beep"}', '{"t": 1, "type": "zz"}',
                  '{"t": 1, "type": "amd", "result": "robot"}', '{"t": 2, "type": "connect"}',
                  '{"t": 1.5, "type": "beep"}', '{"t": 2.1, "type": "transfer", "status": "answered"}',
                  '{"t": 2.2, "type": "hangup"}', '{"t": 3, "type": "end"}', 'junk', 42, None])
    assert r["errors"] == [(3, "before_connect"), (5, "bad_t"), (6, "bad_type"), (7, "bad_field"),
                           (8, "dup_connect"), (9, "out_of_order"), (10, "stray_transfer"),
                           (13, "after_end"), (14, "after_end"), (15, "after_end")]
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"


def test_no_answer_incomplete():
    assert run_call([])["outcome"] == "no_answer"
    assert run_call(L({"t": 5, "type": "end"}))["outcome"] == "no_answer"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 1.0
    print(summary(r))


def test_hangup_during_goodbye_keeps_outcome():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 10, "type": "hangup"},
                   {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["hung_up_by"] == "caller" and r["ended_at"] == 10.0


def test_fuzz_never_crashes():
    import random
    rnd = random.Random(1)
    kinds = ["connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end", "x"]
    for _ in range(3000):
        evs, t = [], 0.0
        for _ in range(rnd.randint(0, 14)):
            t += rnd.choice([0, 0.5, 1, 3, 7, -1])
            e = {"t": t, "type": rnd.choice(kinds)}
            e.update(rnd.choice([{}, {"result": rnd.choice(["human", "machine", "unknown", 1])},
                                 {"text": rnd.choice(["1234", "uh", "billing", "no", "yes", ""]),
                                  "conf": rnd.choice([0.1, 0.9, 2])},
                                 {"digit": rnd.choice(list("0123#*x"))},
                                 {"status": rnd.choice(["answered", "busy", "failed", "no_answer"])}]))
            evs.append(json.dumps(e) if rnd.random() > 0.05 else "{bad")
        r = run_call(evs, max_retries=rnd.randint(0, 3), leave_voicemail=rnd.random() > 0.5)
        assert r["outcome"] in {"completed", "transferred", "transfer_failed", "verify_failed",
                                "voicemail_left", "voicemail_skipped", "abandoned", "no_answer",
                                "incomplete"}
        summary(r)


def test_deep_nesting_is_bad_json_not_crash():
    c = '{"t": 0, "type": "connect"}'
    assert run_call([c, "[" * 100000])["errors"] == [(2, "bad_json")]
    deep = '{"t": 1, "type": "user", "text": "hi", "x": ' + "[" * 100000 + "]" * 100000 + "}"
    assert run_call([c, deep])["errors"] == [(2, "bad_json")]


def test_int_too_large_for_float_not_crash():
    c = '{"t": 0, "type": "connect"}'
    big = "1" + "0" * 400
    r = run_call([c, '{"t": %s, "type": "amd", "result": "human"}' % big])
    assert r["errors"] == [(2, "bad_t")]
    r = run_call([c, '{"t": 0, "type": "user", "text": "x", "conf": %s}' % big])
    assert r["errors"] == [(2, "bad_field")]
    summary(r)
