import json

from call_flow import run_call, summary


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def ev(t, typ, **kw):
    d = {"t": t, "type": typ}
    d.update(kw)
    return d


EXAMPLE = L(
    ev(0, "connect"),
    ev(1.0, "amd", result="human"),
    ev(2.5, "user", text="1 2 3 4"),
    "{bad",
    ev(3.5, "user", text="billing please", conf=0.9),
    ev(6.0, "transfer", status="busy"),
    ev(9.0, "transfer", status="answered"),
    ev(10.0, "end"),
)


def test_example_summary():
    r = run_call(EXAMPLE)
    assert summary(r) == """CALL SUMMARY
outcome: transferred -> front_desk
amd: human  verified: yes  retries: 0  interrupts: 2  errors: 1
ended: 9.000  by: -
     t  action    detail
 1.000  say       greet_verify
 2.500  say       menu
 3.500  say       transfer_notice
 5.500  transfer  billing
 6.000  transfer  front_desk
errors:
  line 4: bad_json"""
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]


def test_completed_hours():
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="human"),
                   ev(3.5, "dtmf", digit="1"), ev(3.6, "dtmf", digit="2"),
                   ev(3.7, "dtmf", digit="3"), ev(3.8, "dtmf", digit="4"),
                   ev(6.0, "dtmf", digit="3"), ev(9.0, "user", text="no thanks"),
                   ev(20, "end")))
    assert r["outcome"] == "completed"
    assert r["hung_up_by"] == "agent"
    assert r["ended_at"] == 11.0
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "menu", "hours", "goodbye", None]


def test_voicemail():
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="machine"), ev(4, "beep"), ev(30, "end")))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="machine"), ev(30, "end")),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["ended_at"] == 1


def test_wrong_pins():
    evs = [ev(0, "connect"), ev(0.5, "amd", result="human")]
    for t in (3, 6, 9):
        evs.append(ev(t, "user", text="nine nine nine nine"))
    evs.append(ev(30, "end"))
    r = run_call(L(*evs))
    assert r["outcome"] == "verify_failed"
    assert r["retries"] == 2


def test_silence_handoff():
    r = run_call(L(ev(0, "connect"), ev(40, "transfer", status="answered"), ev(70, "end")))
    # amd timeout 3 -> greet; prompts end +2, silence +5 each
    assert r["amd"] == "unknown"
    assert [a.get("prompt") or a.get("to") for a in r["actions"]] == [
        "greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"]
    assert r["outcome"] == "transferred" and r["verified"] is False


def test_filler_no_interrupt():
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="human"),
                   ev(1.5, "user", text="uh"), ev(2.0, "user", text="1234", conf=0.3),
                   ev(2.5, "user", text="1234"), ev(5, "end")))
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}]
    assert r["verified"]


def test_errors():
    lines = ["", "# c", ev(1, "user", text="x"), ev(0, "connect"), ev(0, "connect"),
             '{"t": "a", "type": "x"}', '{"t": 1, "type": "zz"}', ev(1, "amd", result="maybe"),
             ev(0.5, "amd", result="human"), ev(0.2, "beep"), ev(2, "transfer", status="busy"),
             ev(3, "end"), ev(4, "user", text="hi"), "[1]"]
    r = run_call(L(*lines))
    assert r["errors"] == [(3, "before_connect"), (5, "dup_connect"), (6, "bad_t"), (7, "bad_type"),
                           (8, "bad_field"), (10, "out_of_order"), (11, "stray_transfer"),
                           (13, "after_end"), (14, "bad_json")]
    assert r["outcome"] == "incomplete"


def test_no_answer_and_garbage():
    assert run_call([])["outcome"] == "no_answer"
    assert run_call([None, 5, "{}", b"\xff"])["outcome"] == "no_answer"


def test_caller_hangup_and_transfer_fail():
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="human"), ev(2, "hangup")))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call(L(ev(0, "connect"), ev(1, "amd", result="human"), ev(2, "user", text="1234"),
                   ev(3, "user", text="agent"), ev(6, "transfer", status="failed"), ev(20, "end")))
    assert r["outcome"] == "transfer_failed"
    assert r["actions"][-1] == {"t": 8, "do": "hangup"}
    print(summary(r))


# ---- fixes after review -------------------------------------------------

H = [ev(0, "connect"), ev(0.5, "amd", result="human")]


def _says(r):
    return [a.get("prompt") or a.get("to") or a["do"] for a in r["actions"]]


def test_spoken_pin_ignores_other_numbers():
    for text in ("oh, it's 1 2 3 4", "I have 2 cards, pin 1234", "oh, 1234",
                 "twelve thirty four", "one two three-four", "o'clock 1234"):
        r = run_call(L(*H, ev(1, "user", text=text), ev(30, "end")))
        assert r["verified"], text


def test_spoken_pin_in_parts():
    r = run_call(L(*H, ev(3, "user", text="one two"), ev(4, "user", text="three four"), ev(5, "end")))
    assert r["verified"] and r["retries"] == 0
    r = run_call(L(*H, ev(3, "user", text="one two"), ev(4, "dtmf", digit="3"),
                   ev(4.2, "dtmf", digit="4"), ev(5, "end")))
    assert r["verified"]


def test_three_wrong_pins_regardless_of_retries():
    evs = L(*H, ev(3, "user", text="1111"), ev(6, "user", text="2222"),
            ev(9, "user", text="3333"), ev(30, "end"))
    assert run_call(evs, max_retries=1)["outcome"] == "verify_failed"
    # wrong, silence, wrong, wrong with the defaults
    r = run_call(L(*H, ev(3, "user", text="1111"), ev(13, "user", text="2222"),
                   ev(20, "user", text="3333"), ev(40, "end")))
    assert r["outcome"] == "verify_failed" and r["retries"] == 3


def test_silence_after_hours_reprompts():
    r = run_call(L(*H, ev(3, "user", text="1234"), ev(6, "dtmf", digit="3"), ev(60, "end")))
    assert _says(r)[:5] == ["greet_verify", "menu", "hours", "retry_menu", "retry_menu"]
    assert "transfer_notice" in _says(r)


def test_beep_or_late_machine_means_voicemail():
    r = run_call(L(ev(0, "connect"), ev(1, "beep"), ev(30, "end")))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left" and r["steps"] == ["detect", "vm"]
    assert r["ended_at"] == 13.0
    r = run_call(L(ev(0, "connect"), ev(4, "amd", result="machine"), ev(6, "beep"), ev(30, "end")))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(L(ev(0, "connect"), ev(1, "beep"), ev(30, "end")), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"


def test_low_conf_while_listening_is_no_match():
    r = run_call(L(*H, ev(3, "user", text="1234"), ev(6, "user", text="blah", conf=0.3), ev(7, "end")))
    assert _says(r)[-1] == "retry_menu" and r["actions"][-1]["t"] == 6.0


def test_menu_matching():
    cases = {"I need a person for billing": "billing", "not cancel, billing": "billing",
             "one": "billing", "press 0": "front_desk", "cancel please": "retention"}
    for text, queue in cases.items():
        r = run_call(L(*H, ev(3, "user", text="1234"), ev(6, "user", text=text), ev(9, "end")))
        assert queue in _says(r), text
    r = run_call(L(*H, ev(3, "user", text="1234"), ev(6, "user", text="I don't want to cancel"),
                   ev(9, "end")))
    assert "retry_menu" in _says(r)


def test_transfer_step_starts_at_notice():
    r = run_call(L(*H, ev(3, "user", text="1234"), ev(6, "dtmf", digit="1"), ev(6.5, "hangup")))
    assert r["steps"] == ["detect", "verify", "menu", "transfer"] and r["outcome"] == "abandoned"


def test_misc_hardening():
    assert run_call(L(ev(0, "connect"), ev(1, "user", text=""), ev(30, "end")))["amd"] == "unknown"
    r = run_call(L(*H, ev(3, "user", text="1234"), ev(6, "dtmf", digit="3"),
                   ev(9, "user", text="that\u2019s all"), ev(60, "end")))
    assert r["outcome"] == "completed"
    r = run_call(L(ev(0, "connect"), ev(3, "amd", result="human"), ev(4, "end")))
    assert isinstance(r["actions"][0]["t"], float)
    assert run_call(L(*H), prompt_len=None, max_retries="x")["outcome"] == "incomplete"
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1' + "0" * 400 + ',"type":"end"}'])
    assert r["errors"] == [(2, "bad_t")]


def test_summary_wide_times():
    r = run_call(L(*H, ev(99, "user", text="1234"), ev(100.5, "dtmf", digit="1"), ev(101, "hangup")),
                 no_input=200)
    lines = summary(r).splitlines()
    assert lines[4] == "      t  action    detail"
    assert lines[-1] == "100.500  say       transfer_notice"
    assert lines[5] == "  0.500  say       greet_verify"
