from call_flow import run_call, summary

BIG = "1" + "0" * 400


def test_huge_int_t_is_bad_t():
    r = run_call(['{"t":0,"type":"connect"}', '{"t": %s, "type": "connect"}' % BIG])
    assert r["errors"] == [(2, "bad_t")]


def test_huge_int_conf_is_bad_field():
    r = run_call(['{"t":0,"type":"connect"}',
                  '{"t": 1, "type": "user", "text": "hi", "conf": %s}' % BIG])
    assert r["errors"] == [(2, "bad_field")]
    summary(r)
