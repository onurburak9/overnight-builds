import json
from call_flow import run_call

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_big_int_t_and_conf_do_not_crash():
    r = run_call(['{"t":0,"type":"connect"}', '{"t": 1' + '0' * 400 + ', "type": "end"}'])
    assert r["errors"] == [(2, "bad_t")]
    r = run_call(['{"t":0,"type":"connect"}',
                  '{"t":0.5,"type":"user","text":"hi","conf": 1' + '0' * 400 + '}',
                  '{"t":30,"type":"end"}'])
    assert r["errors"] == [(2, "bad_field")]
    r = run_call(['{"t":0,"type":"connect"}', '{"t": -1' + '0' * 400 + ', "type": "end"}'])
    assert r["errors"] == [(2, "bad_t")]

def _hours_log(*tail):
    return L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
             {"t": 1.0, "type": "dtmf", "digit": "1"}, {"t": 1.1, "type": "dtmf", "digit": "2"},
             {"t": 1.2, "type": "dtmf", "digit": "3"}, {"t": 1.3, "type": "dtmf", "digit": "4"},
             {"t": 2.0, "type": "dtmf", "digit": "3"}, *tail)

def test_silence_after_hours_reprompts_then_front_desk():
    r = run_call(_hours_log({"t": 60, "type": "end"}))
    says = [(a["t"], a.get("prompt")) for a in r["actions"] if a["do"] == "say"]
    # hours at 2.0 -> no_input at 9.0 -> retry_menu, 16.0 retry_menu, 23.0 handoff
    assert says == [(0.5, "greet_verify"), (1.3, "menu"), (2.0, "hours"),
                    (9.0, "retry_menu"), (16.0, "retry_menu"), (23.0, "transfer_notice"),
                    (45.0, "transfer_failed")]
    assert r["retries"] == 2
    assert {"t": 25.0, "do": "transfer", "to": "front_desk"} in r["actions"]

def test_no_match_after_hours_counts_as_retry():
    r = run_call(_hours_log({"t": 3.0, "type": "user", "text": "blue"},
                            {"t": 4.0, "type": "user", "text": "no thanks"},
                            {"t": 30, "type": "end"}), max_retries=0)
    # max_retries=0: the first no-match hands off
    assert r["actions"][3] == {"t": 3.0, "do": "say", "prompt": "transfer_notice"}
    r = run_call(_hours_log({"t": 3.0, "type": "user", "text": "blue"},
                            {"t": 4.0, "type": "user", "text": "1"},
                            {"t": 60, "type": "end"}))
    assert r["retries"] == 1 and r["actions"][3]["prompt"] == "retry_menu"
    assert r["actions"][5] == {"t": 6.0, "do": "transfer", "to": "billing"}

def test_no_after_hours_still_completes():
    r = run_call(_hours_log({"t": 3.0, "type": "user", "text": "no thanks"},
                            {"t": 30, "type": "end"}))
    assert r["outcome"] == "completed" and r["retries"] == 0 and r["ended_at"] == 5.0
