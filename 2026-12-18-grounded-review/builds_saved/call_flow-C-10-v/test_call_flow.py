import json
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
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":2.5,"type":"user","text":"1 2 3 4"},"{bad",
        {"t":3.5,"type":"user","text":"billing please"},
        {"t":6,"type":"transfer","status":"busy"},
        {"t":9,"type":"transfer","status":"answered"},{"t":10,"type":"end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]

def test_dtmf_pin_and_hours_then_bye():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"},
        *[{"t":3+i*0.1,"type":"dtmf","digit":d} for i,d in enumerate("1234")],
        {"t":4,"type":"dtmf","digit":"3"},
        {"t":7,"type":"user","text":"no thanks"},{"t":20,"type":"end"}))
    assert r["outcome"] == "completed" and r["verified"]
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify","menu","hours","goodbye",None]
    assert r["ended_at"] == 9.0 and r["hung_up_by"] == "agent"
    assert r["interrupts"] == [{"t": 4.0, "prompt": "menu"}]

def test_wrong_pins():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"},
        {"t":3,"type":"user","text":"1111"},{"t":6,"type":"user","text":"2222"},
        {"t":9,"type":"user","text":"3333"},{"t":30,"type":"end"}))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 11.0

def test_machine_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},
        {"t":4,"type":"beep"},{"t":30,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},
        {"t":30,"type":"end"}))
    assert r["actions"][0] == {"t":7.0,"do":"say","prompt":"voicemail"}
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},
        {"t":30,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["ended_at"] == 2.0

def test_silence_handoff_and_fail():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"},
        {"t":100,"type":"end"}))
    assert [a.get("prompt") or a.get("to") for a in r["actions"]] == [
        "greet_verify","retry_verify","retry_verify","transfer_notice","front_desk",
        "transfer_failed",None]
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed"

def test_filler_lowconf_no_interrupt():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
        {"t":1.5,"type":"user","text":"uh"},{"t":1.6,"type":"user","text":"1234","conf":0.3},
        {"t":2.5,"type":"user","text":"1234"},{"t":20,"type":"end"}))
    assert len(r["interrupts"]) == 1

def test_errors():
    r = run_call(["", "# c", '{"t":0,"type":"connect"}', '{"t":"x","type":"user"}',
        '{"t":1,"type":"zzz"}', '{"t":1,"type":"amd","result":"robot"}',
        '{"t":0.5,"type":"connect"}', '{"t":0.2,"type":"beep"}', '{"t":0.1,"type":"beep"}',
        '{"t":1,"type":"transfer","status":"busy"}','{"t":2,"type":"end"}',
        '{"t":3,"type":"beep"}', None, "[1]"])
    # the rejected dup_connect at 0.5 does not move the clock: the beep at 0.2 is in order
    assert r["errors"] == [(4,"bad_t"),(5,"bad_type"),(6,"bad_field"),(7,"dup_connect"),
        (9,"out_of_order"),(10,"stray_transfer"),(12,"after_end"),(13,"bad_json"),(14,"bad_json")]
    r = run_call(['{"t":0,"type":"user","text":"hi"}','{"t":1,"type":"end"}'])
    assert r["outcome"] == "no_answer" and r["errors"] == [(1,"before_connect")]
    print(summary(r))

def test_amd_timeout_and_abandon():
    r = run_call(L({"t":0,"type":"connect"},{"t":3,"type":"amd","result":"machine"},{"t":4,"type":"end"}))
    assert r["amd"] == "machine"
    r = run_call(L({"t":0,"type":"connect"},{"t":5,"type":"hangup"},{"t":6,"type":"end"}))
    assert r["amd"] == "unknown" and r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},{"t":4,"type":"end"}))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 4.0


# ---- regression tests for REVIEW.md findings (see FIX_NOTES.md) ----
C = {"t":0,"type":"connect"}
H = {"t":0.5,"type":"amd","result":"human"}
P = {"t":3,"type":"user","text":"1234"}

def prompts(r):
    return [a.get("prompt") or a.get("to") for a in r["actions"]]

def test_r1_filler_before_amd_is_not_human():
    for w in ("ok", "uh"):
        r = run_call(L(C, {"t":1,"type":"user","text":w},
            {"t":1.5,"type":"amd","result":"machine"}, {"t":2,"type":"beep"}, {"t":30,"type":"end"}))
        assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(L(C, {"t":1,"type":"user","text":"hello?"},
        {"t":1.5,"type":"amd","result":"machine"}, {"t":30,"type":"end"}))
    assert r["amd"] == "human"

def test_r2_rejected_line_does_not_move_clock():
    r = run_call(L({"t":5,"type":"user","text":"hi"}, {"t":1,"type":"connect"}, {"t":9,"type":"end"}))
    assert r["errors"] == [(1,"before_connect")] and r["outcome"] == "incomplete"
    r = run_call(L(C, {"t":50,"type":"transfer","status":"busy"}, {"t":0.5,"type":"amd","result":"human"},
        {"t":1,"type":"user","text":"1234"}))
    assert r["errors"] == [(2,"stray_transfer")] and r["verified"]
    assert r["ended_at"] == 1.0   # not 50 (finding 14)

def test_r3_mixed_and_spoken_pin():
    r = run_call(L(C, H, {"t":3,"type":"dtmf","digit":"1"}, {"t":3.2,"type":"dtmf","digit":"2"},
        {"t":3.5,"type":"user","text":"three four"}, {"t":20,"type":"end"}))
    assert r["verified"]
    r = run_call(L(C, H, {"t":3,"type":"user","text":"one two"},
        {"t":4,"type":"user","text":"three four"}, {"t":20,"type":"end"}))
    assert r["verified"] and "retry_verify" not in prompts(r)
    r = run_call(L(C, H, {"t":3,"type":"user","text":"one two three oh"}, {"t":20,"type":"end"}),
        pin="1230")
    assert r["verified"]
    r = run_call(L(C, H, {"t":3,"type":"dtmf","digit":"1"}, {"t":3.2,"type":"dtmf","digit":"2"},
        {"t":3.5,"type":"user","text":"background noise","conf":0.2},
        {"t":4,"type":"dtmf","digit":"3"}, {"t":4.2,"type":"dtmf","digit":"4"}, {"t":5,"type":"end"}))
    assert r["verified"] and r["retries"] == 0 and prompts(r) == ["greet_verify","menu"]

def test_r4_silence_after_hours_reprompts():
    r = run_call(L(C, H, P, {"t":5,"type":"dtmf","digit":"3"}, {"t":60,"type":"end"}))
    assert prompts(r)[:5] == ["greet_verify","menu","hours","retry_menu","retry_menu"]
    assert r["retries"] == 2 and r["steps"][-1] == "transfer"

def test_r5_lowconf_in_anything_else_enters_menu():
    r = run_call(L(C, H, P, {"t":5,"type":"dtmf","digit":"3"},
        {"t":7.5,"type":"user","text":"blah","conf":0.3}, {"t":60,"type":"end"}))
    assert prompts(r)[3:5] == ["retry_menu","retry_menu"]
    assert r["steps"][:5] == ["detect","verify","menu","anything_else","menu"]

def test_r6_wrong_pin_counts_as_retry():
    r = run_call(L(C, H, {"t":3,"type":"user","text":"1111"}, {"t":6,"type":"user","text":"1234"},
        {"t":7,"type":"end"}))
    assert r["retries"] == 1 and r["verified"]

def test_r13_backchannel_does_not_interrupt():
    r = run_call(L(C, H, P, {"t":3.5,"type":"user","text":"uh huh"}, {"t":30,"type":"end"}))
    assert r["interrupts"] == []
    assert r["actions"][2] == {"t": 10.0, "do": "say", "prompt": "retry_menu"}  # silence, not no-match

def test_r15_messy_lines():
    r = run_call(["\ufeff" + json.dumps(C), json.dumps(H), '{"t":3,"type":"dtmf","digit":1}',
        '{"t":3.1,"type":"dtmf","digit":2}', '{"t":3.2,"type":"dtmf","digit":"3"}',
        '{"t":3.3,"type":"dtmf","digit":4}', '{"t":3.4,"type":"dtmf","digit":12}'])
    assert r["errors"] == [(7,"bad_field")] and r["verified"]
    text = "\n".join(L(C, H, P, {"t":4,"type":"end"}))
    assert run_call(text)["verified"]

def test_r16_summary_wide_times():
    r = run_call(L({"t":100,"type":"connect"},{"t":100.5,"type":"amd","result":"machine"}),
        leave_voicemail=False)
    rows = summary(r).splitlines()
    assert rows[4] == "      t  action    detail" and rows[5] == "100.500  hangup"
