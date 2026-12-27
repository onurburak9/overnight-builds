import json
from call_flow import run_call, summary

BIG = "9" * 400


def test_big_int_t_is_bad_t():
    r = run_call(['{"t": %s, "type": "connect"}' % BIG])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"
    summary(r)


def test_big_int_conf_is_bad_field():
    r = run_call(['{"t":0,"type":"connect"}',
                  '{"t":0.5,"type":"user","text":"hi","conf": %s}' % BIG])
    assert r["errors"] == [(2, "bad_field")]


def _greet_then(text):
    return run_call([json.dumps(e) for e in (
        {"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
        {"t": 1.5, "type": "user", "text": text}, {"t": 2.0, "type": "end"})])


def test_filler_spellings_do_not_interrupt():
    for text in ("uhh", "Uhhh...", "O.K.", "o.k", "Uhh, O.K."):
        r = _greet_then(text)
        assert r["interrupts"] == [], text
        assert r["retries"] == 0, text


def test_real_speech_still_interrupts():
    r = _greet_then("ok 1 2 3 4")
    assert r["interrupts"] == [{"t": 1.5, "prompt": "greet_verify"}] and r["verified"]
