import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

BIG = "9" * 400

def test_huge_int_t_is_bad_t():
    r = run_call(['{"t": %s, "type": "connect"}' % BIG])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"

def test_huge_int_conf_is_bad_field():
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"user","text":"x","conf": %s}' % BIG])
    assert r["errors"] == [(2, "bad_field")]

def test_filler_mix_does_not_interrupt():
    for text in ("uh, ok", "ok ok", "uh... okay", "Uh."):
        r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                       {"t": 1.0, "type": "user", "text": text},
                       {"t": 1.5, "type": "user", "text": "1234"}, {"t": 20, "type": "end"}))
        assert r["interrupts"] == [{"t": 1.5, "prompt": "greet_verify"}], text
        assert [a.get("prompt") for a in r["actions"]][:2] == ["greet_verify", "menu"], text
        assert r["verified"] and r["retries"] == 2, text

def test_real_words_with_filler_still_interrupt():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 1.0, "type": "user", "text": "uh one two three four"}, {"t": 30, "type": "end"}))
    assert r["interrupts"] == [{"t": 1.0, "prompt": "greet_verify"}] and r["verified"]

def test_silence_after_hours_reprompts():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "dtmf", "digit": "3"},
                   {"t": 14, "type": "end"}))
    acts = [(a["t"], a.get("prompt") or a.get("to") or a["do"]) for a in r["actions"]]
    assert acts[:4] == [(0.5, "greet_verify"), (3.0, "menu"), (6.0, "hours"), (13.0, "retry_menu")]
    assert r["retries"] == 1

def test_silence_after_hours_then_no():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "dtmf", "digit": "3"},
                   {"t": 16, "type": "dtmf", "digit": "1"},
                   {"t": 19, "type": "transfer", "status": "answered"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "transferred" and r["transferred_to"] == "billing"
