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
    lines = L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
              {"t":2.5,"type":"user","text":"1 2 3 4"},"{bad",
              {"t":3.5,"type":"user","text":"billing please"},
              {"t":6.0,"type":"transfer","status":"busy"},
              {"t":9.0,"type":"transfer","status":"answered"},{"t":10,"type":"end"})
    r = run_call(lines)
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]

def test_no_answer():
    r = run_call(L({"t":5,"type":"end"}))
    assert r["outcome"] == "no_answer" and r["ended_at"] == 5.0

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":2,"type":"beep"},{"t":30,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":30,"type":"end"}))
    assert r["actions"][0] == {"t":6.0,"do":"say","prompt":"voicemail"}
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":30,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t":1.0,"do":"hangup"}]

def test_verify_failed_and_fillers():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello?"},
                   {"t":1.0,"type":"user","text":"uh"},{"t":1.2,"type":"user","text":"1111","conf":0.3},
                   {"t":3,"type":"dtmf","digit":"9"},{"t":3.1,"type":"dtmf","digit":"9"},
                   {"t":3.2,"type":"dtmf","digit":"9"},{"t":3.3,"type":"dtmf","digit":"9"},
                   {"t":4,"type":"user","text":"five five five five"},
                   {"t":5,"type":"user","text":"0000"},{"t":20,"type":"end"}))
    assert r["amd"] == "human" and r["outcome"] == "verify_failed"
    assert r["interrupts"] == [{"t":4.0,"prompt":"retry_verify"},{"t":5.0,"prompt":"retry_verify"}]
    assert r["actions"][-1] == {"t":7.0,"do":"hangup"}

def test_silence_handoff_and_hours():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"},
                   {"t":1,"type":"dtmf","digit":"1"},{"t":1.1,"type":"dtmf","digit":"2"},
                   {"t":1.2,"type":"dtmf","digit":"3"},{"t":1.3,"type":"dtmf","digit":"4"},
                   {"t":2,"type":"dtmf","digit":"3"},{"t":5,"type":"user","text":"no thanks"},
                   {"t":20,"type":"end"}))
    assert r["outcome"] == "completed" and r["steps"][-1] == "anything_else"
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"},{"t":60,"type":"end"}))
    p = [a.get("prompt") for a in r["actions"]]
    assert p[:3] == ["greet_verify","retry_verify","retry_verify"] and r["retries"] == 2
    assert r["actions"][-3:] == [{"t":23.5,"do":"transfer","to":"front_desk"},{"t":43.5,"do":"say","prompt":"transfer_failed"},{"t":45.5,"do":"hangup"}] and r["outcome"] == "transfer_failed"

def test_errors():
    r = run_call(L({"t":1,"type":"user","text":"x"},{"t":0,"type":"connect"},"","# c",
                   {"type":"amd"},{"t":1,"type":"zz"},{"t":1,"type":"amd","result":"x"},
                   {"t":1,"type":"connect"},{"t":1,"type":"transfer","status":"busy"},
                   {"t":0.5,"type":"beep"},{"t":2,"type":"end"},{"t":3,"type":"beep"}, 5, "[1]"))
    assert r["errors"] == [(1,"before_connect"),(5,"bad_t"),(6,"bad_type"),(7,"bad_field"),
                           (8,"dup_connect"),(9,"stray_transfer"),(10,"out_of_order"),(12,"after_end"),
                           (13,"bad_json"),(14,"bad_json")]
    assert r["outcome"] == "incomplete"
    summary(r)


# ---- regression tests for REVIEW.md findings (see FIX_NOTES.md) ----
C = {"t": 0, "type": "connect"}
H = {"t": 0.5, "type": "amd", "result": "human"}

def U(t, text, **kw):
    return dict({"t": t, "type": "user", "text": text}, **kw)

def D(t, d):
    return {"t": t, "type": "dtmf", "digit": d}

def E(t):
    return {"t": t, "type": "end"}

def prompts(r):
    return [a.get("prompt") for a in r["actions"] if a["do"] == "say"]

def test_f1_huge_ints_do_not_crash():
    big = "9" * 400
    r = run_call(['{"t": %s, "type": "connect"}' % big])
    assert r["errors"] == [(1, "bad_t")]
    r = run_call(L(C) + ['{"t": 1, "type": "user", "text": "hi", "conf": %s}' % big])
    assert r["errors"] == [(2, "bad_field")]
    r = run_call(['{"t": %s, "type": "connect"}' % ("9" * 5000)])   # finding 15
    assert r["errors"] == [(1, "bad_t")]

def test_f2_wrong_pins_count_toward_max_retries():
    r = run_call(L(C, H, U(1, "1111"), U(2, "2222"), E(60)))
    assert prompts(r) == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice",
                          "transfer_failed"]
    assert r["retries"] == 2 and not r["verified"]
    # three wrong PINs still end the call
    r = run_call(L(C, H, U(1, "1111"), U(2, "2222"), U(3, "3333"), E(60)))
    assert r["outcome"] == "verify_failed"

def test_f3_partial_and_split_pin_entry():
    r = run_call(L(C, H, U(3, "one two"), U(4, "three four"), E(60)))
    assert r["verified"] and prompts(r)[:2] == ["greet_verify", "menu"]
    r = run_call(L(C, H, D(3, "1"), D(3.5, "2"), U(4, "three four"), E(60)))
    assert r["verified"]
    # partial keys then other speech: a no-match, not a wrong PIN
    r = run_call(L(C, H, D(3, "1"), D(3.5, "2"), U(4, "sorry what"), U(5, "1234"), E(6)))
    assert r["verified"] and prompts(r) == ["greet_verify", "retry_verify", "menu"]
    # partial entry that times out is a no-match too: 3 such never give verify_failed
    r = run_call(L(C, H, U(1, "12"), E(60)))
    assert r["outcome"] == "transfer_failed" and r["retries"] == 2

def test_f5_log_end_does_not_invent_a_hangup():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"}, E(3)))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 3.0 and r["hung_up_by"] is None
    # an end exactly at the agent's hang-up completes it
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"}, E(14)))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0

def test_f7_beep_before_amd():
    r = run_call(L(C, {"t": 1, "type": "beep"}, {"t": 2, "type": "amd", "result": "machine"}, E(30)))
    assert r["actions"][0] == {"t": 2.0, "do": "say", "prompt": "voicemail"}
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0

def test_f8_transfer_result_at_transfer_start():
    r = run_call(L(C, H, U(1, "1234"), U(2, "billing"),
                   {"t": 4.0, "type": "transfer", "status": "answered"}, E(30)))
    assert r["errors"] == [] and r["outcome"] == "transferred" and r["transferred_to"] == "billing"

def _route(text):
    r = run_call(L(C, H, U(1, "1234"), U(2, text), E(4.5)))
    acts = [a for a in r["actions"] if a["do"] == "transfer"]
    return prompts(r)[2] if not acts else acts[0]["to"]

def test_f9_intent_matching():
    assert _route("I don't want to cancel, just billing") == "billing"
    assert _route("I want to cancel") == "retention"
    assert _route("option one") == "billing"
    assert _route("one") == "billing"
    assert _route("a person for billing please") == "billing"
    assert _route("cancel my billing") == "retry_menu"   # two intents: ask again

def test_f10_oh_as_zero():
    r = run_call(L(C, H, U(1, "one two three oh"), E(60)), pin="1230")
    assert r["verified"]

def test_f12_low_confidence_after_prompt_is_no_match():
    r = run_call(L(C, H, U(1, "1234"), U(4, "billing", conf=0.3), E(60)))
    assert r["actions"][2] == {"t": 4.0, "do": "say", "prompt": "retry_menu"}
    r = run_call(L(C, H, U(1, "1234"), U(2.5, "billing", conf=0.3), E(60)))
    assert r["interrupts"] == [{"t": 1.0, "prompt": "greet_verify"}]   # the PIN's barge-in only
    assert r["actions"][2]["t"] == 8.0   # ignored during the menu prompt; silence re-prompt later

def test_f13_end_at_deadline_starts_no_prompt():
    r = run_call(L(C, H, E(7.5)))
    assert prompts(r) == ["greet_verify"] and r["retries"] == 0

def test_f14_hangup_after_hours_is_completed():
    r = run_call(L(C, H, U(1, "1234"), U(2, "hours"), {"t": 5, "type": "hangup"}, E(6)))
    assert r["outcome"] == "completed" and r["hung_up_by"] == "caller"

def test_f15_dtmf_letters_valid():
    r = run_call(L(C, H, D(1, "A"), E(60)))
    assert r["errors"] == [] and prompts(r)[1] == "retry_verify"

def test_f16_long_pin_keyed():
    r = run_call(L(C, H, *[D(1 + i / 10, c) for i, c in enumerate("12345")], E(60)), pin="12345")
    assert r["verified"]

def test_f17_zero_time_loop_terminates():
    r = run_call(L(C, H, E(9)), no_input=0, prompt_len=0, max_retries=float("inf"))
    assert r["outcome"] == "incomplete"

def test_f18_summary_wide_times_and_bad_results():
    r = run_call(L(C, {"t": 100, "type": "amd", "result": "machine"}, E(200)), leave_voicemail=False,
                 amd_timeout=150)
    lines = summary(r).splitlines()
    assert lines[4] == "      t  action    detail" and lines[5] == "100.000  hangup"
    summary({"actions": [1, None], "errors": [("x",), 5], "interrupts": "z"})
    summary(None)
