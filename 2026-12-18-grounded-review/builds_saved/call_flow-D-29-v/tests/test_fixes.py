import json

from call_flow import run_call, summary


def L(*evs):
    return [json.dumps(e) for e in evs]


def test_unhashable_fields_are_bad_field():
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"amd","result":[]}',
                  '{"t":1,"type":"amd","result":{}}', '{"t":2,"type":"end"}'])
    assert r["errors"] == [(2, "bad_field"), (3, "bad_field")]
    r = run_call(['{"t":1,"type":"transfer","status":["x"]}'])
    assert r["errors"] == [(1, "bad_field")]
    summary(r)


def test_huge_ints_do_not_raise():
    r = run_call(['{"t":1' + '0' * 400 + ',"type":"connect"}'])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"
    r = run_call(['{"t":0,"type":"connect"}',
                  '{"t":1,"type":"user","text":"hi","conf":1' + '0' * 400 + '}'])
    assert r["errors"] == [(2, "bad_field")]
    summary(r)


def test_silence_after_hours_reprompts_then_hands_off():
    base = [{"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
            {"t": 3.5, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "hours"}]
    r = run_call(L(*base, {"t": 14, "type": "end"}))
    acts = [(a["t"], a.get("prompt")) for a in r["actions"]]
    assert acts == [(1.0, "greet_verify"), (3.5, "menu"), (6.0, "hours"), (13.0, "retry_menu")]
    assert r["retries"] == 1 and r["outcome"] == "incomplete"
    r = run_call(L(*base, {"t": 100, "type": "end"}))
    acts = [(a["t"], a["do"], a.get("prompt") or a.get("to")) for a in r["actions"]]
    assert acts[3:6] == [(13.0, "say", "retry_menu"), (20.0, "say", "retry_menu"),
                         (27.0, "say", "transfer_notice")]
    assert acts[6] == (29.0, "transfer", "front_desk") and r["retries"] == 2
    # an explicit "no" still ends the call
    r = run_call(L(*base, {"t": 9, "type": "user", "text": "no thanks"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "completed"


def test_stray_transfer_does_not_move_clock():
    with_stray = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                            {"t": 10, "type": "transfer", "status": "busy"},
                            {"t": 5, "type": "user", "text": "1234"}, {"t": 12, "type": "end"}))
    without = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                         {"t": 5, "type": "user", "text": "1234"}, {"t": 12, "type": "end"}))
    assert with_stray["errors"] == [(3, "stray_transfer")]
    for k in ("actions", "retries", "outcome", "ended_at", "steps", "interrupts"):
        assert with_stray[k] == without[k]


def test_transfer_after_notice_still_accepted():
    # the transfer line arrives after the notice timer fires: not stray
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2.5, "type": "user", "text": "1 2 3 4"}, {"t": 3.5, "type": "user", "text": "billing"},
                   {"t": 6, "type": "transfer", "status": "answered"}, {"t": 7, "type": "end"}))
    assert r["outcome"] == "transferred" and r["transferred_to"] == "billing" and r["errors"] == []
