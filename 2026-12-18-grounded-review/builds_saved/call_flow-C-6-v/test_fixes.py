import json
from call_flow import run_call, summary

C = {"t": 0, "type": "connect"}
H = {"t": 1, "type": "amd", "result": "human"}
V = {"t": 4, "type": "user", "text": "1234"}


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def U(t, text, **kw):
    return dict(t=t, type="user", text=text, **kw)


def prompts(r):
    return [a.get("prompt") for a in r["actions"] if a["do"] == "say"]


def transfers(r):
    return [a["to"] for a in r["actions"] if a["do"] == "transfer"]


def test_huge_numbers_do_not_crash():
    big = "1" + "0" * 400
    r = run_call([json.dumps(C), '{"t": %s, "type": "end"}' % big])
    assert r["errors"] == [(2, "bad_t")]
    r = run_call([json.dumps(C), '{"t":1,"type":"user","text":"x","conf":%s}' % big])
    assert r["errors"] == [(2, "bad_field")]
    r = run_call([json.dumps(C), '{"t":NaN,"type":"end"}', '{"t":1,"type":"user","text":"x","conf":Infinity}'])
    assert r["errors"] == [(2, "bad_t"), (3, "bad_field")]


def test_spoken_pin_with_filler_and_extra_digits():
    for text in ["oh, it is 1234", "one two three for", "oh one two three four",
                 "1234, I'm calling from 5th street", "my pin is 1234 and zip 94110",
                 "I want to say 1 2 3 4"]:
        r = run_call(L(C, H, U(4, text), {"t": 30, "type": "end"}))
        assert r["verified"], text
        assert prompts(r)[:2] == ["greet_verify", "menu"], text
    r = run_call(L(C, H, U(4, "one two three oh"), {"t": 6, "type": "end"}))
    assert not r["verified"] and prompts(r)[-1] == "retry_verify"


def test_menu_words():
    cases = {"I want to close my account": ["retention"],
             "I have one question about hours": [],
             "not billing, I want to cancel": ["retention"],
             "two": ["retention"], "option 1 please": ["billing"],
             "can I talk to a person": ["front_desk"]}
    for text, want in cases.items():
        r = run_call(L(C, H, V, U(7, text), {"t": 12, "type": "end"}))
        assert transfers(r) == want, text
    r = run_call(L(C, H, V, U(7, "I have one question about hours"), {"t": 12, "type": "end"}))
    assert prompts(r)[-1] == "hours"
    r = run_call(L(C, H, V, U(7, "what time do you close"), {"t": 12, "type": "end"}))
    assert prompts(r)[-1] == "hours"
    r = run_call(L(C, H, V, U(7, "I don't want to cancel"), {"t": 8, "type": "end"}))
    assert prompts(r)[-1] == "retry_menu"


def test_no_then_choice_after_hours():
    r = run_call(L(C, H, V, U(7, "hours"), U(10, "no, I need billing"), {"t": 40, "type": "end"}))
    assert transfers(r)[0] == "billing"
    r = run_call(L(C, H, V, U(7, "hours"), U(10, "I'm done with hours, now billing"), {"t": 40, "type": "end"}))
    assert transfers(r)[0] == "billing"
    r = run_call(L(C, H, V, U(7, "hours"), U(10, "no thanks"), {"t": 40, "type": "end"}))
    assert r["outcome"] == "completed"
    r = run_call(L(C, H, V, U(7, "hours"), U(10, "that's all for hours, bye"), {"t": 40, "type": "end"}))
    assert r["outcome"] == "completed"


def test_anything_else_no_match_hands_off():
    evs = [C, H, V]
    t = 7
    for i in range(6):
        evs.append(U(t, "hours" if i % 2 == 0 else "blah"))
        t += 1
    evs.append({"t": 60, "type": "end"})
    r = run_call(L(*evs))
    assert r["retries"] == 2
    assert prompts(r).count("retry_menu") == 2 and "transfer_notice" in prompts(r)
    assert transfers(r)[0] == "front_desk"


def test_backchannel_does_not_interrupt():
    r = run_call(L(C, H, U(2, "yeah"), {"t": 3.5, "type": "end"}))
    assert r["interrupts"] == [] and prompts(r) == ["greet_verify"]
    r = run_call(L(C, H, U(2, "uh huh"), {"t": 3.5, "type": "end"}))
    assert r["interrupts"] == []


def test_low_conf_during_detect_is_not_human():
    r = run_call(L(C, U(0.5, "please leave a message", conf=0.2),
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"


def test_error_precedence_and_clock():
    r = run_call(L(C, {"t": 5, "type": "end"}, {"t": 2, "type": "user", "text": "x"}))
    assert r["errors"] == [(3, "after_end")]
    r = run_call(L(U(5, "hi"), {"t": 1, "type": "connect"}, {"t": 9, "type": "end"}))
    assert r["errors"] == [(1, "before_connect"), (2, "out_of_order")]
    r = run_call(L(C, H, V, {"t": 7, "type": "dtmf", "digit": "A"}, {"t": 8, "type": "end"}))
    assert r["errors"] == [] and prompts(r)[-1] == "retry_menu"


def test_summary_wide_times_align():
    r = run_call(L(C, {"t": 99, "type": "amd", "result": "machine"}, {"t": 100, "type": "beep"},
                   {"t": 200, "type": "end"}), amd_timeout=150)
    lines = summary(r).splitlines()
    head = lines.index("      t  action    detail")
    assert lines[head + 1] == "100.000  say       voicemail"
    assert lines[head + 2] == "112.000  hangup"
