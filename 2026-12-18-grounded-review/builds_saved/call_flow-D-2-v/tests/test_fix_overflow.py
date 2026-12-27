from call_flow import run_call, summary


def test_huge_int_t_is_bad_t_not_crash():
    r = run_call(['{"t": 1' + '0' * 400 + ', "type": "connect"}'])
    assert (1, "bad_t") in r["errors"]
    summary(r)


def test_huge_int_conf_is_bad_field_not_crash():
    r = run_call(['{"t": 0, "type": "connect"}',
                  '{"t": 0.5, "type": "user", "text": "hi", "conf": 1' + '0' * 400 + '}'])
    assert (2, "bad_field") in r["errors"]
    summary(r)


def test_huge_but_finite_t_does_not_crash():
    r = run_call(['{"t": 0, "type": "connect"}',
                  '{"t": 1' + '0' * 300 + ', "type": "end"}'])
    summary(r)


def test_over_digit_limit_int_does_not_crash():
    r = run_call(['{"t": 1' + '0' * 5000 + ', "type": "connect"}'])
    assert r["errors"] and r["errors"][0][0] == 1
