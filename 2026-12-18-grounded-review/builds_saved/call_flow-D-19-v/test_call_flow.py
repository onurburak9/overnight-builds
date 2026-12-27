import json

from call_flow import run_call, summary


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def ev(t, typ, **kw):
    d = {"t": t, "type": typ}
    d.update(kw)
    return d


EXAMPLE = L(
    ev(0, "connect"),
    ev(1.0, "amd", result="human"),
    ev(2.5, "user", text="1 2 3 4"),
    "{bad",
    ev(3.5, "user", text="billing please", conf=0.9),
    ev(6.0, "transfer", status="busy"),
    ev(9.0, "transfer", status="answered"),
    ev(10.0, "end"),
)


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


def test_completed_hours():
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="human"),
                   ev(3.5, "dtmf", digit="1"), ev(3.6, "dtmf", digit="2"),
                   ev(3.7, "dtmf", digit="3"), ev(3.8, "dtmf", digit="4"),
                   ev(6.0, "dtmf", digit="3"), ev(9.0, "user", text="no thanks"),
                   ev(20, "end")))
    assert r["outcome"] == "completed"
    assert r["hung_up_by"] == "agent"
    assert r["ended_at"] == 11.0
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "menu", "hours", "goodbye", None]


def test_voicemail():
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="machine"), ev(4, "beep"), ev(30, "end")))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="machine"), ev(30, "end")),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["ended_at"] == 1


def test_wrong_pins():
    evs = [ev(0, "connect"), ev(0.5, "amd", result="human")]
    for t in (3, 6, 9):
        evs.append(ev(t, "user", text="nine nine nine nine"))
    evs.append(ev(30, "end"))
    r = run_call(L(*evs))
    assert r["outcome"] == "verify_failed"
    assert r["retries"] == 2


def test_silence_handoff():
    r = run_call(L(ev(0, "connect"), ev(40, "transfer", status="answered"), ev(70, "end")))
    # amd timeout 3 -> greet; prompts end +2, silence +5 each
    assert r["amd"] == "unknown"
    assert [a.get("prompt") or a.get("to") for a in r["actions"]] == [
        "greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"]
    assert r["outcome"] == "transferred" and r["verified"] is False


def test_filler_no_interrupt():
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="human"),
                   ev(1.5, "user", text="uh"), ev(2.0, "user", text="1234", conf=0.3),
                   ev(2.5, "user", text="1234"), ev(5, "end")))
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}]
    assert r["verified"]


def test_errors():
    lines = ["", "# c", ev(1, "user", text="x"), ev(0, "connect"), ev(0, "connect"),
             '{"t": "a", "type": "x"}', '{"t": 1, "type": "zz"}', ev(1, "amd", result="maybe"),
             ev(0.5, "amd", result="human"), ev(0.2, "beep"), ev(2, "transfer", status="busy"),
             ev(3, "end"), ev(4, "user", text="hi"), "[1]"]
    r = run_call(L(*lines))
    assert r["errors"] == [(3, "before_connect"), (5, "dup_connect"), (6, "bad_t"), (7, "bad_type"),
                           (8, "bad_field"), (10, "out_of_order"), (11, "stray_transfer"),
                           (13, "after_end"), (14, "bad_json")]
    assert r["outcome"] == "incomplete"


def test_no_answer_and_garbage():
    assert run_call([])["outcome"] == "no_answer"
    assert run_call([None, 5, "{}", b"\xff"])["outcome"] == "no_answer"


def test_caller_hangup_and_transfer_fail():
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="human"), ev(2, "hangup")))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="human"), ev(2, "user", text="1234"),
                   ev(3, "user", text="agent"), ev(6, "transfer", status="failed"), ev(20, "end")))
    assert r["outcome"] == "transfer_failed"
    assert r["actions"][-1] == {"t": 8, "do": "hangup"}
    print(summary(r))


# ---- fixer: regression tests for REVIEW.md findings ----

def test_unhashable_fields_are_bad_field():
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"amd","result":[]}',
                  '{"t":2,"type":"transfer","status":{}}', '{"t":3,"type":"end"}'])
    assert r["errors"] == [(2, "bad_field"), (3, "bad_field")]


def test_huge_int_t_and_conf():
    big = "1" + "0" * 400
    r = run_call(['{"t":0,"type":"connect"}', '{"t":%s,"type":"beep"}' % big,
                  '{"t":1,"type":"user","text":"hi","conf":%s}' % big, '{"t":2,"type":"end"}'])
    assert r["errors"] == [(2, "bad_t"), (3, "bad_field")]


def _verified_then_hours():
    return [ev(0, "connect"), ev(0.5, "amd", result="human"),
            ev(3, "dtmf", digit="1"), ev(3, "dtmf", digit="2"), ev(3, "dtmf", digit="3"),
            ev(3, "dtmf", digit="4"), ev(6, "dtmf", digit="3")]


def test_silence_after_hours_reprompts():
    r = run_call(L(*_verified_then_hours(), ev(40, "end")))
    prompts = [a.get("prompt") or a.get("to") or a["do"] for a in r["actions"]]
    assert prompts == ["greet_verify", "menu", "hours", "retry_menu", "retry_menu",
                       "transfer_notice", "front_desk"]
    assert r["retries"] == 2
    assert r["actions"][3]["t"] == 13.0


def test_talk_over_transfer_notice():
    r = run_call(L(ev(0, "connect"), ev(0.5, "amd", result="human"),
                   ev(1, "user", text="1 2 3 4"), ev(2, "user", text="billing"),
                   ev(2.5, "user", text="wait, actually cancel", conf=0.95), ev(10, "end")))
    assert r["interrupts"][-1] == {"t": 2.5, "prompt": "transfer_notice"}
    assert r["actions"][-1] == {"t": 2.5, "do": "transfer", "to": "billing"}


def test_filler_over_notice_and_goodbye_not_interrupt():
    r = run_call(L(*_verified_then_hours(), ev(9, "user", text="no"),
                   ev(9.5, "user", text="ok"), ev(10, "user", text="wait", conf=0.2),
                   ev(30, "end")))
    assert [i["prompt"] for i in r["interrupts"]] == []
    assert r["outcome"] == "completed" and r["ended_at"] == 11.0
    r = run_call(L(*_verified_then_hours(), ev(9, "user", text="no"),
                   ev(10, "user", text="wait, billing please"), ev(30, "end")))
    assert r["interrupts"] == [{"t": 10, "prompt": "goodbye"}]
    assert r["outcome"] == "completed" and r["actions"][-1] == {"t": 10, "do": "hangup"}
