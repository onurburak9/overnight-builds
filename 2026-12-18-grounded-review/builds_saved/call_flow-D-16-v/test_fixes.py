import json
from call_flow import run_call, summary

BIG = "1" + "0" * 400

def test_huge_int_t_is_bad_t():
    r = run_call(['{"t": 0, "type": "connect"}', '{"t": %s, "type": "end"}' % BIG])
    assert (2, "bad_t") in r["errors"] and r["outcome"] == "incomplete"
    summary(r)

def test_huge_int_conf_is_bad_field():
    r = run_call(['{"t": 0, "type": "connect"}',
                  '{"t": 1, "type": "user", "text": "hi", "conf": %s}' % BIG,
                  '{"t": 2, "type": "end"}'])
    assert r["errors"] == [(2, "bad_field")]

def _hours_log(end):
    return [json.dumps(e) for e in (
        {"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
        {"t": 4, "type": "user", "text": "1234"}, {"t": 7, "type": "user", "text": "hours"},
        {"t": end, "type": "end"})]

def test_silence_after_hours_reprompts_then_hands_off():
    r = run_call(_hours_log(60))
    acts = [(a["t"], a.get("prompt") or a.get("to") or a["do"]) for a in r["actions"]]
    # hours 7 -> silence at 14 retry_menu, 21 retry_menu, 28 handoff notice, 30 transfer
    assert acts[:6] == [(1.0, "greet_verify"), (4.0, "menu"), (7.0, "hours"),
                        (14.0, "retry_menu"), (21.0, "retry_menu"), (28.0, "transfer_notice")]
    assert acts[6] == (30.0, "front_desk")
    assert r["retries"] == 2 and "goodbye" not in [a.get("prompt") for a in r["actions"]]

def test_silence_after_hours_max_retries_zero_hands_off_at_once():
    r = run_call(_hours_log(60), max_retries=0)
    acts = [(a["t"], a.get("prompt") or a.get("to")) for a in r["actions"]]
    assert acts[3] == (14.0, "transfer_notice")
