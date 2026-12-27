"""Regression tests for the review findings (see FIX_NOTES.md)."""
import json
from call_flow import run_call, summary

C = {"t": 0, "type": "connect"}
H = {"t": 0.1, "type": "amd", "result": "human"}


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def E(t):
    return {"t": t, "type": "end"}


def U(t, text, conf=None):
    d = {"t": t, "type": "user", "text": text}
    if conf is not None:
        d["conf"] = conf
    return d


def D(t, digit):
    return {"t": t, "type": "dtmf", "digit": digit}


def menu_after_pin(*evs, end=60, **kw):
    return run_call(L(C, H, U(3, "1234"), *evs, E(end)), **kw)


def prompts(r):
    return [a.get("prompt", a.get("to", a["do"])) for a in r["actions"]]


# 1
def test_partial_keyed_pin_cleared_by_reprompt():
    r = run_call(L(C, H, D(3, "1"), D(3.5, "2"), U(4, "mumble", 0.3), D(7, "3"), D(7.5, "4"),
                   E(40)))
    assert not r["verified"]
    assert "retry_verify" in prompts(r)


# 2
def test_noise_and_fillers_in_detect_do_not_mean_human():
    r = run_call(L(C, U(0.5, "beep message", 0.1), {"t": 1, "type": "amd", "result": "machine"},
                   E(30)))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(L(C, U(0.5, "uh"), {"t": 1, "type": "amd", "result": "machine"}, E(30)))
    assert r["amd"] == "machine"
    r = run_call(L(C, U(0.5, "hello?"), E(30)))
    assert r["amd"] == "human"


# 3
def test_spoken_pin_forms():
    assert run_call(L(C, H, U(3, "one-two-three-four"), E(30)))["verified"]
    assert run_call(L(C, H, U(3, "one oh two three"), E(30)), pin="1023")["verified"]
    assert run_call(L(C, H, U(3, "oh, one two three four"), E(30)))["verified"]
    r = run_call(L(C, H, U(3, "one two"), U(4, "three four"), E(30)))
    assert r["verified"] and "retry_verify" not in prompts(r)
    r = run_call(L(C, H, U(3, "12345"), E(40)))
    assert not r["verified"] and prompts(r)[1] == "retry_verify"
    # an over-long number is a no match, not a wrong PIN: 3 of them do not fail the call
    r = run_call(L(C, H, U(3, "12345"), U(8, "12345"), U(13, "12345"), E(60)))
    assert r["outcome"] != "verify_failed"


# 4
def test_hours_loop_cannot_exceed_max_retries():
    evs, t = [], 6.0
    for _ in range(5):
        evs += [D(t, "3"), U(t + 1, "blah")]
        t += 3
    r = menu_after_pin(*evs, end=200)
    assert r["retries"] <= 2
    assert "transfer_notice" in prompts(r)


def test_wrong_pins_keep_their_own_limit():
    # three wrong PINs still end the call, even with max_retries=0
    r = run_call(L(C, H, U(3, "1111"), U(6, "2222"), U(9, "3333"), E(40)), max_retries=0)
    assert r["outcome"] == "verify_failed"


# 5
def test_menu_intents():
    def route(text):
        r = menu_after_pin(U(6, text), end=6.5)
        acts = [a for a in r["actions"] if a["t"] == 6.0]
        if len(acts) == 1 and acts[0].get("prompt") == "transfer_notice":
            r = menu_after_pin(U(6, text), end=8.5)
            return [a["to"] for a in r["actions"] if a["do"] == "transfer"][0]
        return acts[0]["prompt"]
    assert route("I was charged three times") == "billing"
    assert route("open a dispute on my invoice") == "billing"
    assert route("two") == "retention"
    assert route("option 1") == "billing"
    assert route("press zero") == "front_desk"
    assert route("I don't want to cancel") == "retry_menu"
    assert route("I don't want to cancel, I need my bill") == "billing"
    assert route("close my account") == "retention"
    assert route("I want a refund") == "billing"
    assert route("let me talk to a manager") == "front_desk"
    assert route("customer service") == "front_desk"
    assert route("what are your hours") == "hours"
    assert route("when do you open") == "hours"


# 6
def test_failed_front_desk_transfer_is_retried_once():
    r = menu_after_pin(D(6, "0"), {"t": 8.5, "type": "transfer", "status": "busy"},
                       {"t": 9, "type": "transfer", "status": "answered"})
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
    assert [a["to"] for a in r["actions"] if a["do"] == "transfer"] == ["front_desk"] * 2
    r = menu_after_pin(D(6, "0"), {"t": 8.5, "type": "transfer", "status": "busy"},
                       {"t": 9, "type": "transfer", "status": "busy"})
    assert r["outcome"] == "transfer_failed"


# 7
def test_hangup_outcomes():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 6, "type": "hangup"}))
    assert r["outcome"] == "voicemail_left" and r["hung_up_by"] == "caller"
    r = menu_after_pin(D(6, "3"), {"t": 9, "type": "hangup"})
    assert r["outcome"] == "completed" and r["hung_up_by"] == "caller"
    r = run_call(L(C, H, {"t": 1, "type": "hangup"}))
    assert r["outcome"] == "abandoned"


# 9
def test_dtmf_during_detect_counts_toward_pin():
    r = run_call(L(C, D(0.5, "1"), D(0.6, "2"), D(0.7, "3"), D(0.8, "4"), E(40)))
    assert r["verified"] and r["amd"] == "human" and r["interrupts"] == []


# 10
def test_ok_thanks_after_hours_says_goodbye():
    r = menu_after_pin(D(6, "3"), U(9, "ok thanks"))
    assert r["outcome"] == "completed" and "retry_menu" not in prompts(r)
    assert prompts(r)[-2] == "goodbye"


# 11
def test_error_codes():
    big = "1" + "0" * 400
    r = run_call(['{"t": %s, "type": "connect"}' % big, '{"t":0,"type":"connect"}',
                  '{"t":1,"type":"user","text":"hi","conf":%s}' % big,
                  '{"t":2,"type":"dtmf","digit":5}', '{"t":3,"type":"end"}', '{bad',
                  '{"t":"x","type":"beep"}', '{"t":4,"type":"zz"}'])
    assert r["errors"] == [(1, "bad_t"), (3, "bad_field"), (6, "after_end"), (7, "after_end"),
                           (8, "after_end")]


# 12
def test_summary_aligns_long_times():
    r = run_call(L(C, {"t": 99, "type": "amd", "result": "machine"}, {"t": 100, "type": "beep"},
                   E(200)))
    lines = summary(r).splitlines()
    head = [i for i, x in enumerate(lines) if x.strip().startswith("t  action")][0]
    col = lines[head].index("action")
    for x in lines[head + 1:]:
        if x.startswith("errors"):
            break
        assert x[col - 2:col] == "  " and x[col] != " "
    assert lines[-1] == "errors: none"


# 13
def test_negative_params_do_not_reverse_time():
    r = run_call(L(C, H, E(30)), prompt_len=-5, no_input=-1, amd_timeout=-2)
    ts = [a["t"] for a in r["actions"]]
    assert ts == sorted(ts) and ts[0] >= 0


def test_messy_lines_never_crash():
    run_call([None, 5, b'{"t":1}', '{"t": NaN, "type":"end"}', "{}", '{"t":1e999}',
              '{"t":0,"type":"connect"}', '{"t":1,"type":"dtmf","digit":true}',
              '{"t":2,"type":"user","text":"x","conf":1e999}'])
