import json
from call_flow import run_call, summary


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def says(r):
    return [a.get("prompt", a.get("to", a["do"])) for a in r["actions"]]


EXAMPLE = """CALL SUMMARY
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


def test_example():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2.5, "type": "user", "text": "1 2 3 4", "conf": 0.9}, "{oops",
                   {"t": 3.5, "type": "user", "text": "billing please"},
                   {"t": 6.0, "type": "transfer", "status": "busy"},
                   {"t": 9.0, "type": "transfer", "status": "answered"},
                   {"t": 10, "type": "end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]


def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["hung_up_by"] == "agent" and r["steps"] == ["detect", "vm"]


def test_voicemail_skip_and_beep_timeout():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}


def test_amd_timeout_and_speak_first():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 20, "type": "end"}))
    assert r["amd"] == "unknown" and r["actions"][0]["t"] == 3.0
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 20, "type": "end"}))
    assert r["amd"] == "human" and r["actions"][0]["t"] == 0.5


def test_hours_completed_and_retries():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"},
                   {"t": 3, "type": "dtmf", "digit": "1"}, {"t": 3.1, "type": "dtmf", "digit": "2"},
                   {"t": 3.2, "type": "dtmf", "digit": "3"}, {"t": 3.3, "type": "dtmf", "digit": "4"},
                   {"t": 3.5, "type": "user", "text": "uh"},
                   {"t": 4.0, "type": "user", "text": "hours", "conf": 0.3},
                   # menu ends 5.3, no_input to 10.3 -> retry_menu at 10.3
                   {"t": 13.0, "type": "dtmf", "digit": "3"},
                   {"t": 16.0, "type": "user", "text": "no thanks"},
                   {"t": 30, "type": "end"}))
    assert says(r) == ["greet_verify", "menu", "retry_menu", "hours", "goodbye", "hangup"]
    assert r["outcome"] == "completed" and r["retries"] == 1 and r["ended_at"] == 18.0
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]


def test_verify_failed_and_silence_handoff():
    ev = [{"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"}]
    for i, t in enumerate((3, 6, 9)):
        ev.append({"t": t, "type": "user", "text": "9999"})
    ev.append({"t": 30, "type": "end"})
    r = run_call(L(*ev))
    assert says(r) == ["greet_verify", "retry_verify", "retry_verify", "goodbye", "hangup"]
    assert r["outcome"] == "verify_failed"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "1234"}, {"t": 60, "type": "end"}))
    assert says(r)[2:] == ["retry_menu", "retry_menu", "transfer_notice", "front_desk",
                           "transfer_failed", "hangup"]
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed"  # front_desk timed out


def test_errors():
    r = run_call(["", "# c", '{"t": 0, "type": "user", "text": "x"}', '{"t": 0, "type": "connect"}',
                  '{"t": "a", "type": "beep"}', '{"t": 1, "type": "zz"}',
                  '{"t": 1, "type": "amd", "result": "robot"}', '{"t": 2, "type": "connect"}',
                  '{"t": 1.5, "type": "beep"}', '{"t": 2.1, "type": "transfer", "status": "answered"}',
                  '{"t": 2.2, "type": "hangup"}', '{"t": 3, "type": "end"}', 'junk', 42, None])
    assert r["errors"] == [(3, "before_connect"), (5, "bad_t"), (6, "bad_type"), (7, "bad_field"),
                           (8, "dup_connect"), (9, "out_of_order"), (10, "stray_transfer"),
                           (13, "after_end"), (14, "after_end"), (15, "after_end")]
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"


def test_no_answer_incomplete():
    assert run_call([])["outcome"] == "no_answer"
    assert run_call(L({"t": 5, "type": "end"}))["outcome"] == "no_answer"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 1.0
    print(summary(r))


def test_hangup_during_goodbye_keeps_outcome():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 10, "type": "hangup"},
                   {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["hung_up_by"] == "caller" and r["ended_at"] == 10.0


def test_fuzz_never_crashes():
    import random
    rnd = random.Random(1)
    kinds = ["connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end", "x"]
    for _ in range(3000):
        evs, t = [], 0.0
        for _ in range(rnd.randint(0, 14)):
            t += rnd.choice([0, 0.5, 1, 3, 7, -1])
            e = {"t": t, "type": rnd.choice(kinds)}
            e.update(rnd.choice([{}, {"result": rnd.choice(["human", "machine", "unknown", 1])},
                                 {"text": rnd.choice(["1234", "uh", "billing", "no", "yes", ""]),
                                  "conf": rnd.choice([0.1, 0.9, 2])},
                                 {"digit": rnd.choice(list("0123#*x"))},
                                 {"status": rnd.choice(["answered", "busy", "failed", "no_answer"])}]))
            evs.append(json.dumps(e) if rnd.random() > 0.05 else "{bad")
        r = run_call(evs, max_retries=rnd.randint(0, 3), leave_voicemail=rnd.random() > 0.5)
        assert r["outcome"] in {"completed", "transferred", "transfer_failed", "verify_failed",
                                "voicemail_left", "voicemail_skipped", "abandoned", "no_answer",
                                "incomplete"}
        summary(r)


# ---- fixes after review ----------------------------------------------------------------------
BASE = [{"t": 0, "type": "connect"}, {"t": 0, "type": "amd", "result": "human"}]


def test_huge_numbers_and_deep_nesting_do_not_crash():
    big = "1" + "0" * 400
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"user","text":"x","conf":%s}' % big,
                  '{"t":%s,"type":"beep"}' % big, "[" * 200000,
                  '{"t":%s,"type":"beep"}' % ("9" * 5000), '{"t":2,"type":"end"}'])
    assert r["errors"] == [(2, "bad_field"), (3, "bad_t"), (4, "bad_json"), (5, "bad_t")]
    r = run_call(['{"t":%s,"type":"connect"}' % big])
    assert r["errors"] == [(1, "bad_t")] and r["outcome"] == "no_answer"


def test_close_account_is_cancel_not_hours():
    r = run_call(L(*BASE, {"t": 3, "type": "user", "text": "1234"},
                   {"t": 6, "type": "user", "text": "I want to close my account"},
                   {"t": 9, "type": "transfer", "status": "answered"}, {"t": 10, "type": "end"}))
    assert r["outcome"] == "transferred" and r["transferred_to"] == "retention"
    r = run_call(L(*BASE, {"t": 3, "type": "user", "text": "1234"},
                   {"t": 6, "type": "user", "text": "what time do you close"},
                   {"t": 10, "type": "end"}))
    assert "hours" in says(r)
    r = run_call(L(*BASE, {"t": 3, "type": "user", "text": "1234"},
                   {"t": 6, "type": "user", "text": "open a new account"}, {"t": 10, "type": "end"}))
    assert says(r)[2:] == ["retry_menu"]


def test_spoken_pin_compounds_and_short_pin_is_not_a_strike():
    r = run_call(L(*BASE, {"t": 3, "type": "user", "text": "twelve thirty four"},
                   {"t": 10, "type": "end"}))
    assert r["verified"] and says(r)[:2] == ["greet_verify", "menu"]
    ev = list(BASE) + [{"t": t, "type": "user", "text": "one two three for"} for t in (3, 6, 9)]
    r = run_call(L(*ev, {"t": 60, "type": "end"}))
    assert r["outcome"] != "verify_failed" and r["retries"] == 2
    assert says(r)[:4] == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice"]


def test_keyed_pin_with_trailing_hash():
    keys = [{"t": 3 + i / 10, "type": "dtmf", "digit": d} for i, d in enumerate("1234#")]
    r = run_call(L(*BASE, *keys, {"t": 5, "type": "dtmf", "digit": "1"},
                   {"t": 9, "type": "transfer", "status": "answered"}, {"t": 10, "type": "end"}))
    assert r["interrupts"] == [{"t": 5.0, "prompt": "menu"}] and r["retries"] == 0
    assert r["transferred_to"] == "billing"
    # "12#" still submits early (and is a wrong PIN)
    r = run_call(L(*BASE, {"t": 3, "type": "dtmf", "digit": "1"}, {"t": 3.1, "type": "dtmf", "digit": 2},
                   {"t": 3.2, "type": "dtmf", "digit": "#"}, {"t": 4, "type": "end"}))
    assert says(r)[1] == "retry_verify" and r["errors"] == []


def test_rejected_before_connect_line_does_not_move_clock():
    r = run_call(L({"t": 5, "type": "user", "text": "hi"}, {"t": 1, "type": "connect"},
                   {"t": 6, "type": "end"}))
    assert r["errors"] == [(1, "before_connect")] and r["outcome"] == "incomplete"


def test_after_hours_silence_thanks_and_hangup_complete():
    pre = list(BASE) + [{"t": 3, "type": "user", "text": "1234"},
                        {"t": 6, "type": "user", "text": "hours"}]
    r = run_call(L(*pre, {"t": 60, "type": "end"}))
    assert r["outcome"] == "completed" and says(r)[-4:] == ["retry_menu", "retry_menu",
                                                           "goodbye", "hangup"]
    r = run_call(L(*pre, {"t": 9, "type": "user", "text": "thank you"}, {"t": 60, "type": "end"}))
    assert r["outcome"] == "completed" and r["ended_at"] == 11.0
    r = run_call(L(*pre, {"t": 9, "type": "hangup"}, {"t": 60, "type": "end"}))
    assert r["outcome"] == "completed" and r["hung_up_by"] == "caller"
    r = run_call(L(*pre, {"t": 9, "type": "user", "text": "yes thanks"},
                   {"t": 10, "type": "dtmf", "digit": "0"}, {"t": 60, "type": "end"}))
    assert "transfer_notice" in says(r)
    # unmatched speech after hours still ends at front_desk
    r = run_call(L(*pre, *[{"t": t, "type": "user", "text": "blah blah"} for t in (9, 12, 15)],
                   {"t": 18, "type": "transfer", "status": "answered"}, {"t": 60, "type": "end"}))
    assert r["transferred_to"] == "front_desk"


def test_beep_before_machine_result():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "beep"},
                   {"t": 1.5, "type": "amd", "result": "machine"}, {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 1.5, "do": "say", "prompt": "voicemail"}
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 13.5


def test_low_conf_noise_during_detect_is_not_human():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.2, "type": "user", "text": "noise", "conf": 0.1},
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "machine"


def test_lenient_fields():
    r = run_call(L(*BASE, {"t": 3, "type": "dtmf", "digit": "A"},
                   {"t": 4, "type": "user", "text": "1234", "conf": None}, {"t": 10, "type": "end"}))
    assert r["errors"] == [] and r["verified"]


def test_summary_wide_times():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 100, "type": "amd", "result": "human"},
                   {"t": 200, "type": "end"}), amd_timeout=150)
    lines = summary(r).splitlines()
    assert lines[4] == "      t  action    detail"
    assert lines[5].startswith("100.000  say")
