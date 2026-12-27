import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

def test_example():
    lines = L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
              {"t":2.5,"type":"user","text":"1 2 3 4"},"{oops",
              {"t":3.5,"type":"user","text":"billing please"},
              {"t":6.0,"type":"transfer","status":"failed"},
              {"t":9.0,"type":"transfer","status":"answered"},{"t":10,"type":"end"})
    r = run_call(lines)
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
    assert r["errors"] == [(4, "bad_json")]
    expected = """CALL SUMMARY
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
    assert summary(r) == expected

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":3,"type":"beep"},{"t":20,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["steps"] == ["detect","vm"]
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":20,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["ended_at"] == 1.0

def test_verify_failed_and_hours_completed():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":4,"type":"user","text":"1111"},{"t":7,"type":"user","text":"2222"},
                   {"t":10,"type":"user","text":"three three three three"},{"t":30,"type":"end"}))
    assert r["outcome"] == "verify_failed" and r["hung_up_by"] == "agent" and r["ended_at"] == 12.0
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello?"},
                   *[{"t":3+i*0.1,"type":"dtmf","digit":d} for i,d in enumerate("1234")],
                   {"t":4,"type":"dtmf","digit":"3"},{"t":7,"type":"user","text":"no thanks"},
                   {"t":30,"type":"end"}))
    assert r["amd"] == "human" and r["verified"]
    assert r["outcome"] == "completed", r
    assert r["steps"] == ["detect","verify","menu","anything_else"]

def test_silence_handoff_and_errors():
    r = run_call(L({"t":0,"type":"connect"},{"t":5,"type":"end"}))
    assert r["outcome"] == "incomplete"
    r = run_call(L({"t":0,"type":"connect"},{"t":100,"type":"end"}))
    # amd timeout 3 -> greet 3, retry 10, retry 17, handoff 24, transfer 26, timeout 46,
    # front_desk once more 46, timeout 66 -> transfer_failed 66, hangup 68
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed", r["actions"]
    r = run_call(["", "# c", "[]", '{"t":-1,"type":"x"}', '{"t":1,"type":"x"}',
                  '{"t":1,"type":"user"}', '{"t":1,"type":"user","text":"hi"}',
                  '{"t":0,"type":"connect"}', '{"t":0,"type":"connect"}',
                  '{"t":0.5,"type":"transfer","status":"busy"}', '{"t":0.4,"type":"beep"}', '{"t":0.2,"type":"beep"}',
                  '{"t":1,"type":"end"}', '{"t":2,"type":"beep"}', None, 5])
    assert r["errors"] == [(3,"bad_json"),(4,"bad_t"),(5,"bad_type"),(6,"bad_field"),
        (7,"before_connect"),(9,"dup_connect"),(10,"stray_transfer"),(12,"out_of_order"),
        (14,"after_end"),(15,"bad_json"),(16,"bad_json")]
    assert run_call([])["outcome"] == "no_answer"
    summary(run_call([]))

def test_fillers_low_conf():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":1.5,"type":"user","text":"uh"},{"t":1.7,"type":"user","text":"1234","conf":0.3},
                   {"t":3.5,"type":"user","text":"1234"},{"t":4,"type":"user","text":"cancel","conf":0.4},
                   {"t":4.6,"type":"hangup"},{"t":9,"type":"end"}))
    assert r["interrupts"] == [] and r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"


C = {"t":0,"type":"connect"}
H = {"t":0.5,"type":"amd","result":"human"}
END = {"t":100,"type":"end"}

def says(r):
    return [(a["t"], a.get("prompt") or a.get("to") or a["do"]) for a in r["actions"]]

def test_front_desk_retried_once():
    r = run_call(L(C, H, {"t":3,"type":"user","text":"1234"}, {"t":6,"type":"dtmf","digit":"0"},
                   {"t":9,"type":"transfer","status":"busy"}, {"t":10,"type":"transfer","status":"busy"}, END))
    tr = [a["to"] for a in r["actions"] if a["do"] == "transfer"]
    assert tr == ["front_desk", "front_desk"] and r["outcome"] == "transfer_failed"
    r = run_call(L(C, H, {"t":3,"type":"user","text":"1234"}, {"t":6,"type":"dtmf","digit":"1"},
                   {"t":9,"type":"transfer","status":"busy"}, {"t":10,"type":"transfer","status":"busy"}, END))
    tr = [a["to"] for a in r["actions"] if a["do"] == "transfer"]
    assert tr == ["billing", "front_desk"] and r["outcome"] == "transfer_failed"

def test_filler_after_prompt_is_a_reply():
    r = run_call(L(C, H, {"t":3,"type":"user","text":"1234"}, {"t":6,"type":"dtmf","digit":"3"},
                   {"t":9,"type":"user","text":"ok"}, {"t":10,"type":"end"}))
    assert (9.0, "retry_menu") in says(r) and r["retries"] == 1

def test_detect_ignores_filler_and_low_conf():
    r = run_call(L(C, {"t":0.2,"type":"user","text":"uh"}, {"t":1,"type":"amd","result":"machine"},
                   {"t":2,"type":"beep"}, END))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(L(C, {"t":0.2,"type":"user","text":"hello","conf":0.1},
                   {"t":1,"type":"amd","result":"machine"}, {"t":2,"type":"beep"}, END))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(L(C, {"t":0.2,"type":"user","text":"hello"}, END))
    assert r["amd"] == "human"

def test_beep_before_amd():
    r = run_call(L(C, {"t":1.8,"type":"beep"}, {"t":2,"type":"amd","result":"machine"}, END))
    assert says(r)[0] == (2.0, "voicemail") and r["ended_at"] == 14.0

def test_wrong_pin_resets_consecutive_fails():
    r = run_call(L(C, H, {"t":13,"type":"user","text":"1111"}, {"t":19,"type":"user","text":"blah"},
                   END), max_retries=1)
    # silence -> retry_verify 7.5; wrong PIN 13 resets; "blah" 19 -> retry_verify, not front_desk
    assert (19.0, "retry_verify") in says(r)
    assert r["retries"] == 2

def test_spoken_pin_needs_four_digits():
    r = run_call(L(C, H, {"t":3,"type":"user","text":"I have 2 questions"},
                   {"t":4,"type":"user","text":"1234"}, {"t":5,"type":"end"}))
    assert r["verified"] and r["retries"] == 1

def test_error_order_and_stray_clock():
    r = run_call(L({"t":5,"type":"connect"}, {"t":6,"type":"end"}, {"t":1,"type":"user","text":"x"},
                   {"t":7,"type":"user","text":"x"}))
    assert r["errors"] == [(3, "out_of_order"), (4, "after_end")]
    r = run_call(L(C, H, {"t":8,"type":"transfer","status":"busy"}, {"t":7,"type":"user","text":"1234"}, {"t":8,"type":"end"}))
    assert r["errors"] == [(3, "stray_transfer")] and r["verified"] and r["retries"] == 0

def test_menu_speech():
    def first_choice(text):
        r = run_call(L(C, H, {"t":3,"type":"user","text":"1234"}, {"t":6,"type":"user","text":text}, END))
        return [a for a in r["actions"] if a["t"] == 6.0][0]["prompt"], r
    assert first_choice("press one")[0] == "transfer_notice"
    assert first_choice("I want to open an account")[0] == "retry_menu"
    assert first_choice("when are you open")[0] == "hours"

def test_bad_params_do_not_crash():
    lines = L(C, H, END)
    for kw in ({"amd_timeout": None}, {"max_retries": float("inf")}, {"no_input": "x"},
               {"prompt_len": float("nan")}, {"max_retries": -3}):
        summary(run_call(lines, **kw))
