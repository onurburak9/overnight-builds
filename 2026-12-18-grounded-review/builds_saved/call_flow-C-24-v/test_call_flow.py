import json
from call_flow import run_call, summary


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


EXPECTED = """CALL SUMMARY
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


def test_example_summary():
    lines = L({"t": 0.5, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
              "# comment", "{not json", {"t": 2.5, "type": "user", "text": "1 2 3 4", "conf": 0.9},
              {"t": 3.5, "type": "user", "text": "billing please"},
              {"t": 6.0, "type": "transfer", "status": "busy"},
              {"t": 9.0, "type": "transfer", "status": "answered"},
              {"t": 10.0, "type": "end"})
    r = run_call(lines)
    assert summary(r) == EXPECTED
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}, {"t": 3.5, "prompt": "menu"}]


def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0 and r["hung_up_by"] == "agent"
    assert r["steps"] == ["detect", "vm"]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"}),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]


def test_verify_failed_dtmf_and_fillers():
    ev = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"}]
    t = 3.0
    for _ in range(3):
        for d in "9999":
            ev.append({"t": t, "type": "dtmf", "digit": d}); t += 0.1
        t += 3
    ev.append({"t": 40, "type": "end"})
    r = run_call(L(*ev))
    assert r["amd"] == "human" and r["outcome"] == "verify_failed" and not r["verified"]
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "retry_verify", "retry_verify", "goodbye", None]


def test_silence_handoff_and_errors():
    r = run_call(L({"t": 0.5, "type": "connect"}, {"t": 0.2, "type": "beep"}, {"t": 1, "type": "connect"},
                   {"t": 1, "type": "transfer", "status": "busy"}, {"t": 1, "type": "zzz"},
                   {"t": 1, "type": "user", "text": "uh"}, {"t": 50, "type": "end"},
                   {"t": 60, "type": "hangup"}))
    assert [c for _, c in r["errors"]] == ["out_of_order", "dup_connect", "stray_transfer", "bad_type", "after_end"]
    assert r["retries"] == 2 and r["outcome"] in ("transfer_failed", "incomplete")
    print(summary(r))


def test_before_connect_and_no_answer():
    r = run_call(L({"t": 0, "type": "user", "text": "hi"}, {"t": 1, "type": "end"}))
    assert r["outcome"] == "no_answer" and r["errors"] == [(1, "before_connect")]
    r = run_call([None, 5, "[]", '{"t":"x","type":"end"}', '{"t":1,"type":"amd","result":"x"}'])
    assert [c for _, c in r["errors"]] == ["bad_json", "bad_json", "bad_json", "bad_t", "bad_field"]
    summary(r)


def test_hours_then_no():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.2, "type": "amd", "result": "human"},
                   {"t": 2.5, "type": "user", "text": "one two three four"},
                   {"t": 3.0, "type": "user", "text": "ok", "conf": 0.9},
                   {"t": 3.2, "type": "user", "text": "hours", "conf": 0.3},
                   {"t": 5.0, "type": "dtmf", "digit": "3"},
                   {"t": 8.0, "type": "user", "text": "no that's all"},
                   {"t": 12, "type": "end"}))
    assert r["outcome"] == "completed" and r["hung_up_by"] == "agent" and r["ended_at"] == 10.0
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["interrupts"] == []


# --- fixer: tests for review findings ---------------------------------------
def _verified_menu(*rest, pin_text="1234"):
    return L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
             {"t": 3.5, "type": "user", "text": pin_text}, *rest)


def test_huge_numbers_do_not_crash():
    r = run_call(['{"t": 1' + '0' * 400 + ', "type": "connect"}'])
    assert r["errors"] == [(1, "bad_t")]
    r = run_call(L({"t": 0, "type": "connect"},
                   '{"t": 1, "type": "user", "text": "hi", "conf": 1' + '0' * 400 + '}'))
    assert r["errors"] == [(2, "bad_field")]


def test_machine_cuts_voicemail_off():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "beep"}, {"t": 5, "type": "hangup"}))
    assert r["outcome"] == "voicemail_left" and r["hung_up_by"] == "caller" and r["ended_at"] == 5.0


def test_detect_ignores_fillers_and_noise():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "uh", "conf": 0.1},
                   {"t": 0.7, "type": "user", "text": "hello", "conf": 0.2},
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"


def test_pin_variants():
    def ok(*evs, pin="1234"):
        return run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                          *evs, {"t": 60, "type": "end"}), pin=pin)["verified"]
    assert ok({"t": 3.5, "type": "user", "text": "one two"}, {"t": 4.0, "type": "user", "text": "three four"})
    assert ok({"t": 3.5, "type": "user", "text": "one two oh four"}, pin="1204")
    assert ok({"t": 3.5, "type": "user", "text": "I have 2 kids, it's 1234"})
    assert ok({"t": 3.5, "type": "dtmf", "digit": "1"}, {"t": 3.6, "type": "dtmf", "digit": "2"},
              {"t": 4.0, "type": "user", "text": "three four"})
    assert ok({"t": 3.5, "type": "dtmf", "digit": 1}, {"t": 3.6, "type": "dtmf", "digit": 2},
              {"t": 3.7, "type": "dtmf", "digit": 3}, {"t": 3.8, "type": "dtmf", "digit": 4})
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 3.5, "type": "user", "text": "one two"}, {"t": 9, "type": "end"}))
    # a partial PIN followed by silence is a wrong PIN, like partial keys
    assert [a.get("prompt") for a in r["actions"]][:2] == ["greet_verify", "retry_verify"] and r["retries"] == 0


def test_menu_understanding():
    def first_transfer(text):
        r = run_call(_verified_menu({"t": 6, "type": "user", "text": text}, {"t": 60, "type": "end"}))
        return [a.get("to") for a in r["actions"] if a["do"] == "transfer"][:1]
    assert first_transfer("press 2") == ["retention"]
    assert first_transfer("option one") == ["billing"]
    assert first_transfer("close my account") == ["retention"]
    r = run_call(_verified_menu({"t": 6, "type": "user", "text": "when do you close"}, {"t": 60, "type": "end"}))
    assert "hours" in [a.get("prompt") for a in r["actions"]]


def test_anything_else_answers():
    def after_hours(text):
        r = run_call(_verified_menu({"t": 6, "type": "dtmf", "digit": "3"},
                                    {"t": 9, "type": "user", "text": text}, {"t": 60, "type": "end"}))
        return [a.get("prompt") for a in r["actions"] if a["do"] == "say"][3:4], r["outcome"]
    assert after_hours("I don't need anything else") == (["goodbye"], "completed")
    assert after_hours("not sure")[0] == ["retry_menu"]
    assert after_hours("yes")[0] == ["menu"]


def test_conf_null_and_abcd_keys():
    r = run_call(_verified_menu({"t": 6, "type": "user", "text": "billing", "conf": None},
                                {"t": 60, "type": "end"}))
    assert r["errors"] == [] and r["actions"][3] == {"t": 8.0, "do": "transfer", "to": "billing"}
    r = run_call(_verified_menu({"t": 6, "type": "dtmf", "digit": "A"}, {"t": 60, "type": "end"}))
    assert r["errors"] == [] and r["actions"][2]["prompt"] == "retry_menu"


def test_summary_never_crashes_and_wide_times():
    for bad in ({"actions": [1]}, {"errors": [(1,)]}, {"retries": "x"}, None, {"interrupts": 5}):
        summary(bad)
    s = summary({"outcome": "completed", "actions": [{"t": 123.5, "do": "say", "prompt": "menu"},
                                                     {"t": 1, "do": "hangup"}]})
    rows = s.splitlines()[4:]
    assert rows == ["      t  action    detail", "123.500  say       menu", "  1.000  hangup"]
