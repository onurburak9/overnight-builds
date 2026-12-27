import json
from call_flow import run_call

BIG = "1" + "0" * 400


def test_huge_int_t_is_bad_t():
    for v in (BIG, "-" + BIG):
        r = run_call(['{"t": %s, "type": "connect"}' % v])
        assert r["errors"] == [(1, "bad_t")]
        assert r["outcome"] == "no_answer"


def test_huge_int_conf_is_bad_field():
    for v in (BIG, "-" + BIG):
        r = run_call(['{"t":0,"type":"connect"}',
                      '{"t":1,"type":"user","text":"hi","conf":%s}' % v])
        assert r["errors"] == [(2, "bad_field")]


def test_silence_after_hours_reprompts_then_hands_off():
    lines = [json.dumps(e) for e in (
        {"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
        {"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "hours"},
        {"t": 60, "type": "end"})]
    r = run_call(lines)
    p = [(a["t"], a["do"], a.get("prompt") or a.get("to")) for a in r["actions"]]
    assert p[:3] == [(0.5, "say", "greet_verify"), (3.0, "say", "menu"), (6.0, "say", "hours")]
    assert p[3:] == [(13.0, "say", "retry_menu"), (20.0, "say", "retry_menu"),
                     (27.0, "say", "transfer_notice"), (29.0, "transfer", "front_desk"),
                     (49.0, "say", "transfer_failed"), (51.0, "hangup", None)]
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed"
    assert r["steps"] == ["detect", "verify", "menu", "anything_else", "transfer"]


def test_no_at_anything_else_still_completes():
    lines = [json.dumps(e) for e in (
        {"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
        {"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "hours"},
        {"t": 9, "type": "user", "text": "no thanks"}, {"t": 60, "type": "end"})]
    r = run_call(lines)
    assert r["outcome"] == "completed" and r["ended_at"] == 11.0 and r["hung_up_by"] == "agent"
