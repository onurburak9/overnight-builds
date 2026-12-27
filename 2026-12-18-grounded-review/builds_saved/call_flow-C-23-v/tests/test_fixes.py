"""Regression tests for the review findings that were fixed (see FIX_NOTES.md)."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary, _digits, _menu_choice


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


BASE = [{"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"}]


def U(t, text, **kw):
    return dict({"t": t, "type": "user", "text": text}, **kw)


def K(t, d):
    return {"t": t, "type": "dtmf", "digit": d}


def prompts(r):
    return [a.get("prompt") or a.get("to") or a["do"] for a in r["actions"]]


def run(*evs, **kw):
    return run_call(L(*BASE, *evs), **kw)


# 1 ordinary speech is no match, not a wrong PIN
def test_speech_with_oh_or_one_is_not_a_pin():
    assert _digits("Oh hello, who is this?") == ""
    assert _digits("hold on one second") == ""
    assert _digits("oh one two three") == "0123"
    assert _digits("one two three four") == "1234"
    assert _digits("my pin is 5") == "5"
    assert _digits("one sec, it's 1234") == "1234"
    r = run(U(4, "Oh hello, who is this?"), U(7, "hold on one second"),
            U(10, "oh, ok what"), U(30, "x"), {"t": 40, "type": "end"})
    assert r["outcome"] != "verify_failed"
    assert "transfer_notice" in prompts(r)          # no match x3 -> hand-off


# 2 "close my account" is cancel
def test_close_account_is_cancel():
    assert _menu_choice("I want to close my account") == "cancel"
    assert _menu_choice("I can't open my bill") == "billing"
    assert _menu_choice("when do you close?") == "hours"
    assert _menu_choice("what are your hours") == "hours"
    r = run(U(4, "1234"), U(7, "I want to close my account"),
            {"t": 11, "type": "transfer", "status": "answered"})
    assert r["outcome"] == "transferred" and r["transferred_to"] == "retention"


# 3 wrong-PIN re-prompts count toward max_retries
def test_wrong_pins_count_toward_retry_cap():
    r = run(U(4, "1111"), U(7, "2222"), {"t": 60, "type": "end"})
    p = prompts(r)
    assert p.count("retry_verify") == 2 and r["retries"] == 2
    assert p[3:5] == ["transfer_notice", "front_desk"]
    assert r["actions"][3]["t"] == 14.0
    # the third wrong PIN still ends the call
    r = run(U(4, "1111"), U(7, "2222"), U(10, "3333"), {"t": 60, "type": "end"})
    assert r["outcome"] == "verify_failed" and r["retries"] == 2


# 4 backchannels and empty transcripts do not barge in
def test_backchannels_do_not_interrupt():
    for text in ("uh huh", "mm-hmm", "mm hmm", "yeah", "", "...", "ok"):
        r = run(U(1.5, text), U(4, "1234"), {"t": 5, "type": "end"})
        assert r["interrupts"] == [], text
        assert prompts(r) == ["greet_verify", "menu"], text


# 5 any speech during detection means human
def test_low_conf_speech_first_is_human():
    r = run_call(L({"t": 0, "type": "connect"}, U(1, "hello", conf=0.3), {"t": 2, "type": "end"}))
    assert r["amd"] == "human" and r["actions"][0] == {"t": 1.0, "do": "say", "prompt": "greet_verify"}
    r = run_call(L({"t": 0, "type": "connect"}, U(1, "uh"), {"t": 2, "type": "end"}))
    assert r["amd"] == "human"
    r = run_call(L({"t": 0, "type": "connect"}, U(1, ""), {"t": 4, "type": "end"}))
    assert r["amd"] == "unknown"


# 8 caller hangs up after hearing the hours
def test_hangup_after_hours_is_completed():
    r = run(U(4, "1234"), K(7, "3"), {"t": 10, "type": "hangup"})
    assert r["outcome"] == "completed" and r["hung_up_by"] == "caller"
    r = run(U(4, "1234"), K(7, "3"), {"t": 8, "type": "hangup"})   # mid-hours
    assert r["outcome"] == "abandoned"


# 9 spoken menu numbers
def test_spoken_menu_numbers():
    for text, queue in (("one", "billing"), ("press 2", "retention"), ("zero", "front_desk")):
        r = run(U(4, "1234"), U(7, text), {"t": 11, "type": "transfer", "status": "answered"})
        assert r["transferred_to"] == queue, text
    from call_flow import _spoken_key
    assert _spoken_key("I need one thing") is None and _spoken_key("option three") == "3"
    r = run(U(4, "1234"), U(7, "three"), {"t": 20, "type": "end"})
    assert "hours" in prompts(r)


# 10 negation and agent + topic
def test_menu_negation_and_agent_topic():
    assert _menu_choice("please don't cancel") is None
    assert _menu_choice("don't cancel, I have a billing question") == "billing"
    assert _menu_choice("I don't want to cancel") is None
    assert _menu_choice("I need a person about my bill") == "billing"
    assert _menu_choice("I'm not sure, billing?") == "billing"
    assert _menu_choice("I can't pay my bill") == "billing"


# 11 keyed PIN length follows pin
def test_keyed_pin_length_follows_pin():
    keys = [K(3 + i * 0.2, d) for i, d in enumerate("12345")]
    r = run(*keys, {"t": 10, "type": "end"}, pin="12345")
    assert r["verified"] and r["retries"] == 0


# 12 PIN edge cases
def test_pin_edge_cases():
    assert _digits("twelve thirty four") == "1234"
    r = run(U(4, "twelve thirty four"), {"t": 6, "type": "end"})
    assert r["verified"]
    # partial keys then silence -> a wrong PIN attempt
    r = run(K(4, "1"), K(4.5, "2"), {"t": 20, "type": "end"})
    assert prompts(r)[1] == "retry_verify" and r["actions"][1]["t"] == 9.5
    # keys then the rest spoken
    r = run(K(4, "1"), K(4.5, "2"), U(5, "three four"), {"t": 6, "type": "end"})
    assert r["verified"]
    r = run(K(4, "1"), K(4.5, "2"), U(5, "34"), {"t": 6, "type": "end"})
    assert r["verified"]


# 13 huge numbers get the right code
def test_huge_numbers():
    big = "1" + "0" * 400
    lines = ['{"t": %s, "type": "connect"}' % big,
             json.dumps({"t": 0, "type": "connect"}),
             '{"t": 1, "type": "user", "text": "hi", "conf": %s}' % big,
             '{"t": 1, "type": "dtmf", "digit": %s}' % big]
    r = run_call(lines)
    assert r["errors"] == [(1, "bad_t"), (3, "bad_field"), (4, "bad_field")]


# 14 non-list input never crashes
def test_non_list_input():
    for bad in (5, 3.2, object()):
        r = run_call(bad)
        assert r["outcome"] == "no_answer"
    assert run_call(iter([json.dumps({"t": 0, "type": "connect"})]))["outcome"] == "incomplete"


# 18 summary keeps the table aligned past 100 s
def test_summary_wide_times():
    r = run_call(L({"t": 98, "type": "connect"}, {"t": 99, "type": "amd", "result": "human"},
                   {"t": 120, "type": "end"}))
    lines = summary(r).splitlines()
    table = lines[4:]
    assert table[0] == "      t  action    detail"
    assert table[1] == " 99.000  say       greet_verify"
    assert table[2] == "106.000  say       retry_verify"
