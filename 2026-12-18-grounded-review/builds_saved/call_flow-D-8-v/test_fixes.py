import json
from call_flow import run_call

def L(*evs):
    return [json.dumps(e) if isinstance(e, dict) else e for e in evs]

def test_huge_int_t_and_conf_do_not_crash():
    r = run_call(['{"t": 1' + '0' * 400 + ', "type": "connect"}'])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"
    r = run_call(['{"t":0,"type":"connect"}',
                  '{"t":0,"type":"user","text":"a","conf":1' + '0' * 400 + '}',
                  '{"t":1,"type":"amd","result":"human"}', '{"t":2,"type":"end"}'])
    assert r["errors"] == [(2, "bad_field")] and r["amd"] == "human"

def test_silence_after_hours_reprompts_then_hands_off():
    ev = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"}]
    ev += [{"t": 1.0 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]
    ev += [{"t": 2.0, "type": "dtmf", "digit": "3"}, {"t": 60, "type": "end"}]
    r = run_call(L(*ev))
    seq = [(a["t"], a.get("prompt") or a.get("to") or a["do"]) for a in r["actions"]]
    assert seq[:6] == [(0.5, "greet_verify"), (1.3, "menu"), (2.0, "hours"),
                       (9.0, "retry_menu"), (16.0, "retry_menu"), (23.0, "transfer_notice")], seq
    assert seq[6] == (25.0, "front_desk") and r["retries"] == 2

def test_hours_then_no_still_completes():
    ev = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
          {"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "hours"},
          {"t": 9, "type": "user", "text": "no thanks"}, {"t": 30, "type": "end"}]
    r = run_call(L(*ev))
    assert r["outcome"] == "completed" and r["hung_up_by"] == "agent"
