import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call

BIG = "1" + "0" * 400


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def test_huge_int_t_is_bad_t_not_crash():
    r = run_call(['{"t": %s, "type": "connect"}' % BIG])
    assert r["errors"] == [(1, "bad_t")]
    assert r["outcome"] == "no_answer"
    r = run_call(['{"t": -%s, "type": "connect"}' % BIG])
    assert r["errors"] == [(1, "bad_t")]


def test_huge_int_conf_is_bad_field_not_crash():
    r = run_call(['{"t": 0, "type": "connect"}',
                  '{"t": 1, "type": "user", "text": "hi", "conf": %s}' % BIG,
                  '{"t": 2, "type": "end"}'])
    assert r["errors"] == [(2, "bad_field")]


def test_ordinary_int_t_and_conf_still_valid():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "user", "text": "1234", "conf": 1},
                   {"t": 30, "type": "end"}))
    assert r["errors"] == [] and r["verified"]


def test_silence_after_hours_reprompts_then_hands_off():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   *[{"t": 2 + i * .1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 3, "type": "dtmf", "digit": "3"}, {"t": 60, "type": "end"}))
    acts = [(a["t"], a["do"], a.get("prompt") or a.get("to")) for a in r["actions"]]
    assert acts[:6] == [(1.0, "say", "greet_verify"), (2.3, "say", "menu"),
                        (3.0, "say", "hours"), (10.0, "say", "retry_menu"),
                        (17.0, "say", "retry_menu"), (24.0, "say", "transfer_notice")]
    assert r["retries"] == 2
    assert "goodbye" not in [a.get("prompt") for a in r["actions"]]


def test_silence_after_hours_reprompt_then_menu_choice():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "user", "text": "1234"},
                   {"t": 3, "type": "dtmf", "digit": "3"},
                   {"t": 11, "type": "dtmf", "digit": "1"},
                   {"t": 20, "type": "transfer", "status": "answered"}, {"t": 60, "type": "end"}))
    assert r["retries"] == 1 and r["transferred_to"] == "billing"
