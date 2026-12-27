import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example():
    lines = L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
              {"t":2.5,"type":"user","text":"1 2 3 4"}, "{bad",
              {"t":3.5,"type":"user","text":"billing please"},
              {"t":6.0,"type":"transfer","status":"busy"},
              {"t":9.0,"type":"transfer","status":"answered"},{"t":9.0,"type":"end"})
    r = run_call(lines)
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
    s = summary(r)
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
    assert s == exp, s

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":2,"type":"beep"},{"t":20,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":20,"type":"end"}))
    assert r["actions"][0] == {"t":6.0,"do":"say","prompt":"voicemail"}
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":20,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"

def test_verify_fail_and_hours():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello?"},
        {"t":3,"type":"user","text":"1111"},{"t":6,"type":"user","text":"2222"},{"t":9,"type":"user","text":"3333"},{"t":30,"type":"end"}))
    assert r["outcome"] == "verify_failed" and r["retries"] == 2 and r["actions"][-1] == {"t":11.0,"do":"hangup"}
    ks = [{"t":3+i*0.2,"type":"dtmf","digit":d} for i,d in enumerate("1234")]
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},*ks,
        {"t":5,"type":"dtmf","digit":"3"},{"t":7.5,"type":"user","text":"no thanks"},{"t":30,"type":"end"}))
    assert r["outcome"] == "completed" and r["steps"] == ["detect","verify","menu","anything_else"], r

def test_silence_handoff_and_noise():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":1.5,"type":"user","text":"uh"},{"t":1.6,"type":"user","text":"1234","conf":0.3},{"t":100,"type":"end"}))
    assert r["interrupts"] == [] and r["retries"] == 2
    assert [a.get("prompt", a.get("to")) for a in r["actions"]] == ["greet_verify","retry_verify","retry_verify","transfer_notice","front_desk","transfer_failed",None]
    assert r["outcome"] == "transfer_failed"

def test_errors():
    r = run_call(["", "# c", '{"t":1,"type":"user","text":"x"}', '{"t":0,"type":"connect"}', '{"t":0,"type":"connect"}',
                  '{"t":"a","type":"x"}', '{"t":1,"type":"zz"}', '{"t":1,"type":"amd","result":"robot"}',
                  '{"t":0.5,"type":"transfer","status":"busy"}', '{"t":0.2,"type":"amd","result":"human"}',
                  '{"t":0.1,"type":"beep"}', '{"t":5,"type":"end"}', '{"t":6,"type":"beep"}', None, 5])
    assert r["errors"] == [(3,"before_connect"),(5,"dup_connect"),(6,"bad_t"),(7,"bad_type"),(8,"bad_field"),
                           (9,"stray_transfer"),(10,"out_of_order"),(11,"out_of_order"),(13,"after_end"),(14,"bad_json"),(15,"bad_json")], r["errors"]
    assert r["outcome"] == "incomplete"
    assert run_call([])["outcome"] == "no_answer"

def test_abandoned():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},{"t":2,"type":"hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller" and r["ended_at"] == 2.0


# ---- regression tests for the review fixes (FIX_NOTES.md) ----
C = {"t": 0, "type": "connect"}
H = {"t": 0.5, "type": "amd", "result": "human"}

def U(t, text, **kw):
    return dict({"t": t, "type": "user", "text": text}, **kw)

def test_huge_numbers_do_not_crash():
    big = "9" * 400
    assert run_call(['{"t": %s, "type": "connect"}' % big])["errors"] == [(1, "bad_t")]
    r = run_call(['{"t":0,"type":"connect"}', '{"t":0,"type":"user","text":"x","conf":%s}' % big])
    assert r["errors"] == [(2, "bad_field")]
    assert run_call(5)["outcome"] == "no_answer"

def test_leading_oh_is_filler_in_pin_and_menu():
    r = run_call(L(C, H, U(3, "oh, one two three four"), {"t": 30, "type": "end"}))
    assert r["verified"] is True
    r = run_call(L(C, H, U(3, "one oh two three"), {"t": 30, "type": "end"}), pin="1023")
    assert r["verified"] is True
    r = run_call(L(C, H, U(2, "1234"), U(3, "oh, one"), {"t": 30, "type": "end"}))
    assert {"t": 5.0, "do": "transfer", "to": "billing"} in r["actions"]

def test_keys_before_greeting_are_kept():
    ks = [{"t": 0.5 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]
    r = run_call(L(C, *ks, {"t": 20, "type": "end"}))
    assert r["verified"] is True and r["amd"] == "human"
    # one early key: silence timer still runs from the end of the greeting
    r = run_call(L(C, ks[0], {"t": 20, "type": "end"}))
    assert r["actions"][1] == {"t": 7.5, "do": "say", "prompt": "retry_verify"}

def test_only_pin_length_entries_are_pin_attempts():
    r = run_call(L(C, H, U(2, "my pin is 12"), U(3, "I have 2"), U(4, "call 3"), {"t": 30, "type": "end"}))
    assert r["outcome"] != "verify_failed" and r["actions"][3]["prompt"] == "transfer_notice"
    ks = [{"t": 3 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("123456")]
    assert run_call(L(C, H, *ks, {"t": 30, "type": "end"}), pin="123456")["verified"] is True

def test_hangup_during_voicemail_recording():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 5, "type": "hangup"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["hung_up_by"] == "caller" and r["ended_at"] == 5.0

def test_early_beep_starts_voicemail_on_machine_result():
    r = run_call(L(C, {"t": 0.5, "type": "beep"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 1.0, "do": "say", "prompt": "voicemail"}

def test_menu_weak_words_and_negation():
    pre = [C, H, U(2, "1234")]
    def first_queue(text):
        r = run_call(L(*pre, U(3, text), {"t": 30, "type": "end"}))
        return [a for a in r["actions"] if a["do"] != "hangup"][2]
    assert first_queue("I want to open a new line, billing")["prompt"] == "transfer_notice"
    r = run_call(L(*pre, U(3, "I want to open a new line, billing"), {"t": 30, "type": "end"}))
    assert {"t": 5.0, "do": "transfer", "to": "billing"} in r["actions"]
    r = run_call(L(*pre, U(3, "I need a person to fix my bill"), {"t": 30, "type": "end"}))
    assert {"t": 5.0, "do": "transfer", "to": "billing"} in r["actions"]
    r = run_call(L(*pre, U(3, "not billing, cancel"), {"t": 30, "type": "end"}))
    assert {"t": 5.0, "do": "transfer", "to": "retention"} in r["actions"]
    assert first_queue("when are you open")["prompt"] == "hours"

def test_unicode_digits():
    r = run_call(L(C, H, U(3, "\uff11\uff12\uff13\uff14"), {"t": 30, "type": "end"}))
    assert r["verified"] is True

def test_summary_wide_times_align():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 100, "type": "beep"},
                   {"t": 200, "type": "end"}), beep_timeout=200)
    lines = summary(r).splitlines()
    assert lines[4] == "      t  action    detail"
    assert lines[5] == "100.000  say       voicemail"
