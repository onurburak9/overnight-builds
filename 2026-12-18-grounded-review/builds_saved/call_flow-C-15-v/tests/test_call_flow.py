import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L({"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
            {"t": 2.5, "type": "user", "text": "one two three four"}, "{bad",
            {"t": 3.5, "type": "user", "text": "billing please", "conf": 0.9},
            {"t": 6.0, "type": "transfer", "status": "busy"},
            {"t": 9.0, "type": "transfer", "status": "answered"}, {"t": 10, "type": "end"})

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

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["actions"][-1] == {"t": 15.0, "do": "hangup"}
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["hung_up_by"] == "agent"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}

def test_silence_handoff_and_amd_timeout():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 100, "type": "end"}))
    prompts = [a.get("prompt") or a.get("to") for a in r["actions"]]
    assert r["amd"] == "unknown"
    assert prompts[:4] == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice"]
    assert r["actions"][1]["t"] == 10.0 and r["retries"] == 2
    assert r["outcome"] == "transfer_failed"

def test_verify_failed_and_dtmf():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["actions"][-1] == {"t": 11.0, "do": "hangup"}
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   *[{"t": 3 + i * .5, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 6, "type": "dtmf", "digit": "3"}, {"t": 8.5, "type": "user", "text": "no"},
                   {"t": 30, "type": "end"}))
    assert r["verified"] and r["outcome"] == "completed"
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]

def test_filler_lowconf_no_interrupt():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 1.5, "type": "user", "text": "uh"},
                   {"t": 2.0, "type": "user", "text": "1234", "conf": 0.3},
                   {"t": 3.5, "type": "user", "text": "1234"}, {"t": 4, "type": "hangup"}))
    assert r["interrupts"] == [] and r["verified"] and r["outcome"] == "abandoned"
    assert r["hung_up_by"] == "caller"

def test_errors():
    r = run_call(["", "# c", '{"t":1,"type":"user","text":"x"}', '{"t":0,"type":"connect"}',
                  '{"t":"a","type":"connect"}', '{"t":1,"type":"nope"}', '{"t":1,"type":"amd"}',
                  '{"t":0.5,"type":"beep"}', '{"t":2,"type":"connect"}', '{"t":2,"type":"transfer","status":"busy"}',
                  '[1]', '{"t":3,"type":"end"}', '{"t":4,"type":"beep"}'])
    assert r["errors"] == [(3, "before_connect"), (5, "bad_t"), (6, "bad_type"), (7, "bad_field"),
                           (9, "dup_connect"), (10, "stray_transfer"),
                           (11, "bad_json"), (13, "after_end")]
    assert r["outcome"] == "incomplete"
    assert run_call([])["outcome"] == "no_answer"

def test_out_of_order_and_menu_retry():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 3.5, "type": "dtmf", "digit": "1"}, {"t": 3.0, "type": "beep"},
                   *[{"t": 3.6 + i * .1, "type": "dtmf", "digit": d} for i, d in enumerate("234")],
                   {"t": 6, "type": "user", "text": "pizza"}, {"t": 9, "type": "dtmf", "digit": "9"},
                   {"t": 12, "type": "user", "text": "what"}, {"t": 15, "type": "transfer", "status": "answered"},
                   {"t": 16, "type": "end"}))
    assert (4, "out_of_order") in r["errors"]
    assert r["retries"] == 2 and r["transferred_to"] == "front_desk" and r["outcome"] == "transferred"

def test_transfer_timeout_and_give_up():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "user", "text": "1234"}, {"t": 3, "type": "user", "text": "cancel"},
                   {"t": 100, "type": "end"}))
    acts = [(a["t"], a["do"], a.get("prompt") or a.get("to")) for a in r["actions"]]
    assert acts[-4:] == [(5.0, "transfer", "retention"), (25.0, "transfer", "front_desk"),
                         (45.0, "say", "transfer_failed"), (47.0, "hangup", None)]
    assert r["outcome"] == "transfer_failed" and r["transferred_to"] is None


# ---- regressions for REVIEW.md findings (fix stage) ----
C = {"t": 0, "type": "connect"}
H = {"t": 1, "type": "amd", "result": "human"}

def _flow(r):
    return [(a["t"], a["do"], a.get("prompt") or a.get("to")) for a in r["actions"]]

def test_huge_numbers_do_not_crash():
    big = "1" + "0" * 400
    r = run_call([json.dumps(C), '{"t":%s,"type":"end"}' % big,
                  '{"t":2,"type":"user","text":"hi","conf":%s}' % big, '{"t":3,"type":"end"}'])
    assert r["errors"] == [(2, "bad_t"), (3, "bad_field")]

def test_stray_transfer_does_not_move_clock():
    r = run_call(L(C, H, {"t": 9, "type": "transfer", "status": "busy"},
                   {"t": 7.5, "type": "user", "text": "1234"}, {"t": 20, "type": "end"}))
    assert r["errors"] == [(3, "stray_transfer")]
    ts = [a["t"] for a in r["actions"]]
    assert ts == sorted(ts)
    assert _flow(r)[:2] == [(1.0, "say", "greet_verify"), (7.5, "say", "menu")]
    # a transfer that is due (timer fired before it) is still accepted
    r = run_call(EXAMPLE)
    assert r["errors"] == [(4, "bad_json")]

def test_oh_interjection_before_spoken_pin():
    r = run_call(L(C, H, {"t": 4, "type": "user", "text": "oh, one two three four"},
                   {"t": 30, "type": "end"}))
    assert r["verified"]
    r = run_call(L(C, H, {"t": 4, "type": "user", "text": "oh one two three"},
                   {"t": 30, "type": "end"}), pin="0123")
    assert r["verified"]

def test_pin_with_trailing_hash():
    r = run_call(L(C, H, *[{"t": 4 + i / 10, "type": "dtmf", "digit": d}
                           for i, d in enumerate("1234#")], {"t": 6, "type": "end"}))
    assert r["verified"] and r["retries"] == 0 and r["interrupts"] == []
    assert _flow(r) == [(1.0, "say", "greet_verify"), (4.3, "say", "menu")]
    # '#' later in the menu (not right after the PIN) is still a bad key
    r = run_call(L(C, H, {"t": 4, "type": "user", "text": "1234"},
                   {"t": 5, "type": "dtmf", "digit": "#"}, {"t": 6, "type": "end"}))
    assert r["retries"] == 1

def test_three_wrong_pins_regardless_of_max_retries():
    r = run_call(L(C, H, {"t": 4, "type": "user", "text": "1111"},
                   {"t": 7, "type": "user", "text": "2222"},
                   {"t": 10, "type": "user", "text": "3333"}, {"t": 40, "type": "end"}),
                 max_retries=1)
    assert r["outcome"] == "verify_failed"
    r = run_call(L(C, H, {"t": 4, "type": "user", "text": "1111"},
                   {"t": 7, "type": "user", "text": "1234"}, {"t": 40, "type": "end"}),
                 max_retries=0)
    assert r["verified"]

def test_menu_intent_matching():
    def to(text):
        r = run_call(L(C, H, {"t": 4, "type": "user", "text": "1234"},
                       {"t": 5, "type": "user", "text": text},
                       {"t": 9, "type": "transfer", "status": "answered"},
                       {"t": 10, "type": "end"}))
        return r["transferred_to"] or [a.get("prompt") for a in r["actions"]][2]
    assert to("I don't want to cancel, just billing") == "billing"
    assert to("I need someone to help with my bill") == "billing"
    assert to("I want to open a billing question") == "billing"
    assert to("I didn't get my bill") == "billing"
    assert to("cancel") == "retention"
    assert to("can I talk to a person") == "front_desk"
    assert to("when do you open") == "hours"

def test_thanks_after_hours_is_goodbye():
    r = run_call(L(C, H, {"t": 4, "type": "user", "text": "1234"},
                   {"t": 5, "type": "dtmf", "digit": "3"},
                   {"t": 8, "type": "user", "text": "thanks"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "completed" and r["retries"] == 0

def test_low_conf_speech_does_not_prove_human():
    r = run_call(L(C, {"t": 0.5, "type": "user", "text": "hello", "conf": 0.1},
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
