import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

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
    r = run_call(L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
                   {"t":2.5,"type":"user","text":"one two three four"},"{oops",
                   {"t":3.5,"type":"user","text":"billing please","conf":0.9},
                   {"t":6.0,"type":"transfer","status":"busy"},
                   {"t":9.0,"type":"transfer","status":"answered"},{"t":10,"type":"end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]
    assert r["interrupts"] == [{"t":2.5,"prompt":"greet_verify"},{"t":3.5,"prompt":"menu"}]

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":3,"type":"beep"},{"t":30,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":30,"type":"end"}))
    assert r["actions"][0] == {"t":6.0,"do":"say","prompt":"voicemail"}
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"

def test_verify_failed_and_silence():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello"},
                   {"t":3,"type":"user","text":"9999"},{"t":6,"type":"user","text":"1111"},
                   {"t":9,"type":"user","text":"2222"},{"t":30,"type":"end"}))
    assert r["outcome"] == "verify_failed" and r["amd"] == "human"
    assert r["actions"][-1] == {"t":11.0,"do":"hangup"}
    r = run_call(L({"t":0,"type":"connect"},{"t":60,"type":"end"}))
    # amd timeout 3 -> greet 3, retries at 10, 17, handoff at 24
    assert r["retries"] == 2 and r["amd"] == "unknown"
    assert [a.get("prompt") for a in r["actions"][:4]] == ["greet_verify","retry_verify","retry_verify","transfer_notice"]
    assert r["outcome"] == "transfer_failed"

def test_dtmf_hours_completed():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   *[{"t":3+i*0.2,"type":"dtmf","digit":d} for i,d in enumerate("1234")],
                   {"t":4,"type":"user","text":"uh","conf":0.9},
                   {"t":4.2,"type":"user","text":"billing","conf":0.3},
                   {"t":5,"type":"dtmf","digit":"3"},{"t":8,"type":"user","text":"no thanks"},
                   {"t":20,"type":"end"}))
    assert r["outcome"] == "completed" and r["verified"]
    assert r["steps"] == ["detect","verify","menu","anything_else"]
    assert r["interrupts"] == [{"t":5.0,"prompt":"menu"}]

def test_errors():
    r = run_call(L("", "# c", {"t":0,"type":"user","text":"x"}, {"t":0,"type":"connect"},
                   {"t":"a","type":"x"}, {"t":1,"type":"zzz"}, {"t":1,"type":"amd","result":"robot"},
                   {"t":0.5,"type":"connect"}, {"t":2,"type":"connect"}, {"t":2.1,"type":"transfer","status":"answered"},
                   {"t":3,"type":"hangup"}, {"t":4,"type":"end"}, {"t":5,"type":"beep"}, "[1]", 42, None))
    assert r["errors"] == [(3,"before_connect"),(5,"bad_t"),(6,"bad_type"),(7,"bad_field"),
                           (8,"dup_connect"),(9,"dup_connect"),(10,"stray_transfer"),(13,"after_end"),
                           (14,"bad_json"),(15,"bad_json"),(16,"bad_json")]
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"

def test_misc():
    assert run_call([{"t":1}])["outcome"] == "incomplete"
    assert run_call(L({"t":0,"type":"end"}))["outcome"] == "no_answer"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},{"t":2,"type":"end"}))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 2.0
    summary(run_call([]))
    summary({})

def test_out_of_order_and_fallback_fail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":0.5,"type":"user","text":"x"},
                   {"t":2,"type":"user","text":"1234"},{"t":5,"type":"dtmf","digit":"2"},
                   {"t":7.5,"type":"transfer","status":"failed"},{"t":8,"type":"transfer","status":"no_answer"},
                   {"t":20,"type":"end"}))
    assert r["errors"] == [(3,"out_of_order")]
    assert r["outcome"] == "transfer_failed"
    assert [a["do"] for a in r["actions"]][-4:] == ["transfer","transfer","say","hangup"]
    assert r["actions"][-1]["t"] == 10.0

def test_menu_retries_handoff_answered():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":3,"type":"user","text":"1234"},{"t":5.5,"type":"user","text":"pizza"},
                   {"t":8,"type":"dtmf","digit":"9"},{"t":11,"type":"user","text":"weather"},
                   {"t":15,"type":"transfer","status":"answered"},{"t":16,"type":"end"}))
    assert r["retries"] == 2 and r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"


# ----- regression tests for the review fixes (FIX_NOTES.md) -----
C = {"t": 0, "type": "connect"}
H = {"t": 1, "type": "amd", "result": "human"}

def _transfers(r):
    return [a["to"] for a in r["actions"] if a["do"] == "transfer"]

def test_huge_numbers_do_not_crash():
    big = "1" * 401
    assert run_call(['{"t": %s, "type": "connect"}' % big])["errors"] == [(1, "bad_t")]
    r = run_call(L(C, '{"t": 0.5, "type": "user", "text": "hi", "conf": %s}' % big))
    assert r["errors"] == [(2, "bad_field")]

def test_rejected_lines_do_not_move_clock():
    r = run_call(L({"t": 10, "type": "user", "text": "hi"}, {"t": 5, "type": "connect"},
                   {"t": 6, "type": "amd", "result": "human"}, {"t": 20, "type": "end"}))
    assert r["errors"] == [(1, "before_connect")]
    assert r["amd"] == "human" and r["steps"][:2] == ["detect", "verify"]
    r = run_call(L(C, H, {"t": 2, "type": "transfer", "status": "answered"},
                   {"t": 1.5, "type": "user", "text": "1234"}, {"t": 30, "type": "end"}))
    assert r["errors"] == [(3, "stray_transfer")] and r["verified"]

def test_filler_or_noise_does_not_end_detection():
    for ev in ({"t": 0.5, "type": "user", "text": "uh"},
               {"t": 0.5, "type": "user", "text": "hello", "conf": 0.2}):
        r = run_call(L(C, ev, {"t": 1, "type": "amd", "result": "machine"},
                       {"t": 2, "type": "beep"}, {"t": 30, "type": "end"}))
        assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"

def test_wrong_pin_reprompts_count_as_retries():
    r = run_call(L(C, H, {"t": 3.5, "type": "user", "text": "1111"},
                   {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["retries"] == 2

def test_spoken_pin_parsing():
    r = run_call(L(C, H, {"t": 3.5, "type": "user", "text": "one two three for"},
                   {"t": 30, "type": "end"}))
    assert r["verified"]
    # a stray number is not a PIN attempt: it is a no-match re-prompt
    r = run_call(L(C, H, {"t": 3.5, "type": "user", "text": "I have 2 kids"},
                   {"t": 4, "type": "user", "text": "1234"}, {"t": 5, "type": "end"}))
    assert r["verified"] and r["retries"] == 1

def test_menu_intent_matching():
    pin = {"t": 3.5, "type": "user", "text": "1234"}
    r = run_call(L(C, H, pin, {"t": 6, "type": "dtmf", "digit": "3"},
                   {"t": 9, "type": "user", "text": "yes billing please"}, {"t": 30, "type": "end"}))
    assert _transfers(r)[0] == "billing"
    for text in ("I can't open my bill", "option one"):
        r = run_call(L(C, H, pin, {"t": 6, "type": "user", "text": text}, {"t": 40, "type": "end"}))
        assert _transfers(r)[0] == "billing", text
    r = run_call(L(C, H, pin, {"t": 6, "type": "dtmf", "digit": "3"},
                   {"t": 9, "type": "user", "text": "no thanks"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "completed"
