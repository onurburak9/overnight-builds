import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example_summary():
    lines = L({"t": 0.0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
              {"t": 2.5, "type": "user", "text": "1 2 3 4"}, "{bad",
              {"t": 3.5, "type": "user", "text": "billing please", "conf": 0.9},
              {"t": 6.0, "type": "transfer", "status": "busy"},
              {"t": 9.0, "type": "transfer", "status": "answered"},
              {"t": 9.0, "type": "end"})
    r = run_call(lines)
    exp = """CALL SUMMARY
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
    assert summary(r) == exp
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["errors"] == [(4, "bad_json")]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["actions"] == [{"t": 3.0, "do": "say", "prompt": "voicemail"}, {"t": 15.0, "do": "hangup"}]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 20, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["hung_up_by"] == "agent"

def test_verify_failed_and_retries():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 11.0
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 100, "type": "end"}))
    prompts = [a.get("prompt") for a in r["actions"]]
    assert prompts[:4] == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice"]
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed"

def test_hours_dtmf_fillers():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 1.5, "type": "user", "text": "uh"},
                   {"t": 1.6, "type": "user", "text": "1234", "conf": 0.3},
                   {"t": 3.2, "type": "dtmf", "digit": "1"}, {"t": 3.4, "type": "dtmf", "digit": "2"},
                   {"t": 3.6, "type": "dtmf", "digit": "3"}, {"t": 3.8, "type": "dtmf", "digit": "4"},
                   {"t": 4.0, "type": "dtmf", "digit": "3"},
                   {"t": 7.0, "type": "user", "text": "no thanks"},
                   {"t": 20, "type": "end"}))
    assert r["verified"] and r["outcome"] == "completed" and r["hung_up_by"] == "agent"
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["interrupts"] == [{"t": 4.0, "prompt": "menu"}]

def test_errors():
    r = run_call(["", "# c", "[1]", '{"t":"x","type":"end"}', '{"t":1,"type":"zz"}',
                  '{"t":1,"type":"amd","result":"bot"}', '{"t":1,"type":"user","text":"hi"}',
                  '{"t":1,"type":"connect"}', '{"t":0.5,"type":"beep"}', '{"t":2,"type":"connect"}',
                  '{"t":2,"type":"transfer","status":"busy"}', '{"t":3,"type":"hangup"}',
                  '{"t":4,"type":"end"}', '{"t":5,"type":"beep"}', None, 5])
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
                           (7, "before_connect"), (9, "out_of_order"), (10, "dup_connect"),
                           (11, "stray_transfer"), (14, "after_end"), (15, "bad_json"), (16, "bad_json")]
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    assert run_call([])["outcome"] == "no_answer"
    assert run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "end"}))["outcome"] == "incomplete"


# ----- fixes for REVIEW.md -------------------------------------------------
C = {"t": 0, "type": "connect"}
H = {"t": 0.5, "type": "amd", "result": "human"}

def U(t, text, **kw):
    return dict({"t": t, "type": "user", "text": text}, **kw)

def D(t, d):
    return {"t": t, "type": "dtmf", "digit": d}

def E(t):
    return {"t": t, "type": "end"}

def test_huge_int_is_bad_t_and_bad_field():
    big = "9" * 400
    r = run_call(['{"t":0,"type":"connect"}', '{"t":%s,"type":"end"}' % big])
    assert r["errors"] == [(2, "bad_t")]
    r = run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"user","text":"x","conf":%s}' % big])
    assert r["errors"] == [(2, "bad_field")]

def test_stray_transfer_has_no_effect():
    r = run_call(L(C, H, {"t": 500, "type": "transfer", "status": "answered"},
                   U(1, "1234"), D(2, "1"), E(600)))
    assert r["errors"] == [(3, "stray_transfer")]
    assert r["verified"] and r["actions"][:3] == [
        {"t": 0.5, "do": "say", "prompt": "greet_verify"},
        {"t": 1.0, "do": "say", "prompt": "menu"},
        {"t": 2.0, "do": "say", "prompt": "transfer_notice"}]

def test_transfer_result_at_placement_time():
    r = run_call(L(C, H, U(1, "1234"), D(3.5, "1"),
                   {"t": 5.5, "type": "transfer", "status": "failed"}, E(30)))
    assert r["errors"] == []
    assert {"t": 5.5, "do": "transfer", "to": "billing"} in r["actions"]
    assert {"t": 5.5, "do": "transfer", "to": "front_desk"} in r["actions"]

def test_repeated_fillers_ignored():
    r = run_call(L(C, H, U(1, "uh uh"), U(1.2, "um, okay"), U(1.4, "ok ok"), E(3)))
    assert r["interrupts"] == [] and r["retries"] == 0

def test_yes_thanks_back_to_menu():
    base = [C, H, U(1, "1234"), D(2, "3")]
    r = run_call(L(*base, U(5, "yes thanks"), E(6)))
    assert r["actions"][-1] == {"t": 5.0, "do": "say", "prompt": "menu"}
    r = run_call(L(*base, U(5, "no thanks"), E(30)))
    assert r["outcome"] == "completed"
    r = run_call(L(*base, U(5, "thank you"), E(30)))
    assert r["outcome"] == "completed"

def test_spoken_menu_key_and_oh_zero():
    r = run_call(L(C, H, U(1, "1234"), U(4, "press one"), E(6)))
    assert {"t": 6.0, "do": "transfer", "to": "billing"} in r["actions"]
    r = run_call(L(C, H, U(1, "oh one two three"), E(3)), pin="0123")
    assert r["verified"]
    r = run_call(L(C, H, U(1, "oh I forgot"), E(3)), pin="0123")
    assert not r["verified"] and r["retries"] == 1

def test_beep_before_machine_verdict():
    r = run_call(L(C, {"t": 1, "type": "beep"}, {"t": 1.5, "type": "amd", "result": "machine"}, E(30)))
    assert r["actions"][0] == {"t": 1.5, "do": "say", "prompt": "voicemail"}
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 13.5

def test_low_conf_speech_does_not_detect_human():
    r = run_call(L(C, U(0.5, "uh", conf=0.1), {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "beep"}, E(30)))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"

def test_summary_wide_times_aligned():
    r = run_call(L(C, {"t": 99, "type": "amd", "result": "machine"}, {"t": 100, "type": "beep"}, E(200)),
                 amd_timeout=200)
    rows = summary(r).splitlines()[4:]
    assert rows == ["      t  action    detail",
                    "100.000  say       voicemail",
                    "112.000  hangup"]
    assert "CALL SUMMARY" in summary({"actions": [None, 5]})
