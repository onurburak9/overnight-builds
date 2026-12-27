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
        {"t":2.5,"type":"user","text":"1 2 3 4"},"{oops",
        {"t":3.5,"type":"user","text":"billing please","conf":0.9},
        {"t":6,"type":"transfer","status":"busy"},{"t":9,"type":"transfer","status":"answered"},
        {"t":10,"type":"end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]
    assert r["errors"] == [(4,"bad_json")]

def test_filler_lowconf_no_interrupt():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello?"},
        {"t":1,"type":"user","text":"uh"},{"t":1.2,"type":"user","text":"1234","conf":0.3},
        {"t":3,"type":"dtmf","digit":"1"},{"t":3.1,"type":"dtmf","digit":"2"},
        {"t":3.2,"type":"dtmf","digit":"3"},{"t":3.3,"type":"dtmf","digit":"4"},
        {"t":4,"type":"dtmf","digit":"3"},{"t":7,"type":"user","text":"no thanks"},
        {"t":20,"type":"end"}))
    assert r["interrupts"] == [{"t":4.0,"prompt":"menu"}]
    assert r["outcome"] == "completed" and r["hung_up_by"] == "agent" and r["ended_at"] == 9.0
    assert r["steps"] == ["detect","verify","menu","anything_else"]

def test_verify_failed():
    evs=[{"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"}]
    for i,t in enumerate((4,7,10)):
        evs.append({"t":t,"type":"user","text":"0000"})
    evs.append({"t":30,"type":"end"})
    r = run_call(L(*evs))
    assert r["outcome"] == "verify_failed"
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify","retry_verify","retry_verify","goodbye",None]
    assert r["retries"] == 2

def test_silence_handoff():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},{"t":100,"type":"end"}))
    p=[(a["t"],a["do"],a.get("prompt") or a.get("to")) for a in r["actions"]]
    assert p == [(1,"say","greet_verify"),(8,"say","retry_verify"),(15,"say","retry_verify"),
                 (22,"say","transfer_notice"),(24,"transfer","front_desk"),(44,"say","transfer_failed"),(46,"hangup",None)]
    assert r["outcome"] == "transfer_failed" and r["retries"] == 2

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},{"t":4,"type":"beep"},{"t":30,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},{"t":30,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["ended_at"] == 2.0
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},{"t":30,"type":"end"}))
    assert r["actions"][0] == {"t":7.0,"do":"say","prompt":"voicemail"}

def test_errors_and_outcomes():
    lines = ["", "# c", json.dumps({"t":0,"type":"user","text":"x"}), json.dumps({"t":1,"type":"connect"}),
             json.dumps({"t":"a","type":"amd"}), json.dumps({"t":2,"type":"zzz"}),
             json.dumps({"t":2,"type":"amd","result":"robot"}), json.dumps({"t":0.5,"type":"beep"}),
             json.dumps({"t":2,"type":"connect"}), json.dumps({"t":2,"type":"transfer","status":"busy"}),
             json.dumps({"t":2.5,"type":"hangup"}), json.dumps({"t":3,"type":"end"}), json.dumps({"t":4,"type":"beep"}), None, 5]
    r = run_call(lines)
    assert r["errors"] == [(3,"before_connect"),(5,"bad_t"),(6,"bad_type"),(7,"bad_field"),(8,"out_of_order"),
                           (9,"dup_connect"),(10,"stray_transfer"),(13,"after_end"),(14,"bad_json"),(15,"bad_json")]
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    assert run_call([json.dumps({"t":0,"type":"end"})])["outcome"] == "no_answer"
    assert run_call([json.dumps({"t":0,"type":"connect"}), json.dumps({"t":1,"type":"end"})])["outcome"] == "incomplete"
    assert run_call([])["outcome"] == "no_answer"
    summary(run_call(["garbage"]))

def test_hours_and_agent():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"unknown"},
        {"t":3,"type":"user","text":"one two three four"},{"t":5,"type":"user","text":"what are your hours"},
        {"t":8,"type":"user","text":"yes"},{"t":11,"type":"dtmf","digit":"0"},
        {"t":15,"type":"transfer","status":"answered"},{"t":16,"type":"end"}))
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
    assert r["steps"] == ["detect","verify","menu","anything_else","menu","transfer"]


# ---- fixes for REVIEW.md ------------------------------------------------
C = {"t": 0, "type": "connect"}
H = {"t": 1, "type": "amd", "result": "human"}
P = {"t": 2.5, "type": "user", "text": "1234"}

def u(t, text, **kw):
    return dict({"t": t, "type": "user", "text": text}, **kw)

def acts(r):
    return [(a["t"], a["do"], a.get("prompt") or a.get("to")) for a in r["actions"]]

def test_huge_numbers_do_not_crash():
    big = 10 ** 400
    r = run_call(['{"t": %d, "type": "connect"}' % big])
    assert r["errors"] == [(1, "bad_t")]
    r = run_call(L(C, H, '{"t": 2, "type": "user", "text": "x", "conf": %d}' % big, {"t": 3, "type": "end"}))
    assert r["errors"] == [(3, "bad_field")]
    assert run_call(5)["outcome"] == "no_answer"

def test_transfer_answer_at_deadline_is_first_leg():
    r = run_call(L(C, H, P, u(3.5, "billing"), {"t": 25.5, "type": "transfer", "status": "answered"},
                   {"t": 30, "type": "end"}))
    assert r["outcome"] == "transferred" and r["transferred_to"] == "billing"
    assert [a for a in acts(r) if a[1] == "transfer"] == [(5.5, "transfer", "billing")]

def test_transfer_status_at_notice_end_still_counts():
    r = run_call(L(C, H, P, u(3.5, "billing"), {"t": 5.5, "type": "transfer", "status": "answered"},
                   {"t": 6, "type": "end"}))
    assert r["transferred_to"] == "billing" and r["errors"] == []

def test_lone_oh_is_filler():
    r = run_call(L(C, H, P, u(5, "oh"), {"t": 6, "type": "end"}))
    assert r["outcome"] == "incomplete" and r["retries"] == 0 and len(r["actions"]) == 2
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}]  # the PIN, not the "oh"
    # but "oh" still reads as zero inside a PIN
    r = run_call(L(C, H, u(2.5, "one two oh four"), {"t": 3, "type": "end"}), pin="1204")
    assert r["verified"]

def test_wrong_pins_count_toward_max_retries():
    r = run_call(L(C, H, u(2, "1111"), u(3, "2222"), {"t": 40, "type": "end"}))
    assert [a for a in acts(r) if a[2] == "retry_verify"] == [(2, "say", "retry_verify"), (3, "say", "retry_verify")]
    assert r["retries"] == 2
    assert (10.0, "say", "transfer_notice") in acts(r)

def test_silence_after_hours_reprompts():
    r = run_call(L(C, H, P, u(5, "hours"), {"t": 60, "type": "end"}))
    assert acts(r)[:5] == [(1, "say", "greet_verify"), (2.5, "say", "menu"), (5, "say", "hours"),
                           (12, "say", "retry_menu"), (19, "say", "retry_menu")]
    assert (26, "say", "transfer_notice") in acts(r) and r["retries"] == 2

def test_spoken_key_with_extra_words():
    r = run_call(L(C, H, P, u(5, "one please"), {"t": 6, "type": "end"}))
    assert r["steps"][-1] == "transfer" and r["actions"][-1]["prompt"] == "transfer_notice"
    r = run_call(L(C, H, P, u(5, "press 2"), {"t": 8, "type": "end"}))
    assert r["actions"][-1] == {"t": 7.0, "do": "transfer", "to": "retention"}

def test_keyword_collisions():
    r = run_call(L(C, H, P, u(5, "close my account"), {"t": 8, "type": "end"}))
    assert r["actions"][-1] == {"t": 7.0, "do": "transfer", "to": "retention"}
    r = run_call(L(C, H, P, u(5, "when do you close"), {"t": 6, "type": "end"}))
    assert r["actions"][-1]["prompt"] == "hours"
    r = run_call(L(C, H, P, u(5, "billion"), {"t": 6, "type": "end"}))
    assert r["actions"][-1]["prompt"] == "retry_menu"

def test_voicemail_cut_off_by_hangup():
    m = {"t": 1, "type": "amd", "result": "machine"}
    r = run_call(L(C, m, {"t": 2, "type": "beep"}, {"t": 5, "type": "hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call(L(C, m, {"t": 2, "type": "beep"}, {"t": 14, "type": "hangup"}))
    assert r["outcome"] == "voicemail_left"

def test_detect_ignores_filler_and_noise():
    r = run_call(L(C, u(0.5, "uh"), u(0.55, "hello", conf=0.2), {"t": 0.6, "type": "amd", "result": "machine"},
                   {"t": 1, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"

def test_dtmf_letters_and_bom():
    r = run_call(["\ufeff" + json.dumps(C), json.dumps(H), json.dumps({"t": 2, "type": "dtmf", "digit": "A"}),
                  json.dumps({"t": 3, "type": "end"})])
    assert r["errors"] == [] and r["retries"] == 1 and r["actions"][-1]["prompt"] == "retry_verify"

def test_yes_thats_all_closes():
    r = run_call(L(C, H, P, u(5, "hours"), u(8, "yes that's all"), {"t": 20, "type": "end"}))
    assert r["outcome"] == "completed" and r["actions"][-2]["prompt"] == "goodbye"

def test_summary_wide_times_align():
    r = run_call(L(C, {"t": 100, "type": "amd", "result": "human"}, {"t": 101, "type": "end"}), amd_timeout=200)
    rows = summary(r).splitlines()
    assert rows[4] == "      t  action    detail"
    assert rows[5] == "100.000  say       greet_verify"
