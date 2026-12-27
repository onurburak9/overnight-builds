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


def test_example_summary():
    lines = L({"t": 0.5, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
              "# comment", "{not json", {"t": 2.5, "type": "user", "text": "1 2 3 4", "conf": 0.9},
              {"t": 3.5, "type": "user", "text": "billing please"},
              {"t": 6.0, "type": "transfer", "status": "busy"},
              {"t": 9.0, "type": "transfer", "status": "answered"},
              {"t": 10.0, "type": "end"})
    r = run_call(lines)
    assert summary(r) == EXPECTED
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}, {"t": 3.5, "prompt": "menu"}]


def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0 and r["hung_up_by"] == "agent"
    assert r["steps"] == ["detect", "vm"]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"}),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]


def test_verify_failed_dtmf_and_fillers():
    ev = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"}]
    t = 3.0
    for _ in range(3):
        for d in "9999":
            ev.append({"t": t, "type": "dtmf", "digit": d}); t += 0.1
        t += 3
    ev.append({"t": 40, "type": "end"})
    r = run_call(L(*ev))
    assert r["amd"] == "human" and r["outcome"] == "verify_failed" and not r["verified"]
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "retry_verify", "retry_verify", "goodbye", None]


def test_silence_handoff_and_errors():
    r = run_call(L({"t": 0.5, "type": "connect"}, {"t": 0.2, "type": "beep"}, {"t": 1, "type": "connect"},
                   {"t": 1, "type": "transfer", "status": "busy"}, {"t": 1, "type": "zzz"},
                   {"t": 1, "type": "user", "text": "uh"}, {"t": 50, "type": "end"},
                   {"t": 60, "type": "hangup"}))
    assert [c for _, c in r["errors"]] == ["out_of_order", "dup_connect", "stray_transfer", "bad_type", "after_end"]
    assert r["retries"] == 2 and r["outcome"] in ("transfer_failed", "incomplete")
    print(summary(r))


def test_before_connect_and_no_answer():
    r = run_call(L({"t": 0, "type": "user", "text": "hi"}, {"t": 1, "type": "end"}))
    assert r["outcome"] == "no_answer" and r["errors"] == [(1, "before_connect")]
    r = run_call([None, 5, "[]", '{"t":"x","type":"end"}', '{"t":1,"type":"amd","result":"x"}'])
    assert [c for _, c in r["errors"]] == ["bad_json", "bad_json", "bad_json", "bad_t", "bad_field"]
    summary(r)


def test_hours_then_no():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.2, "type": "amd", "result": "human"},
                   {"t": 2.5, "type": "user", "text": "one two three four"},
                   {"t": 3.0, "type": "user", "text": "ok", "conf": 0.9},
                   {"t": 3.2, "type": "user", "text": "hours", "conf": 0.3},
                   {"t": 5.0, "type": "dtmf", "digit": "3"},
                   {"t": 8.0, "type": "user", "text": "no that's all"},
                   {"t": 12, "type": "end"}))
    assert r["outcome"] == "completed" and r["hung_up_by"] == "agent" and r["ended_at"] == 10.0
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["interrupts"] == []
