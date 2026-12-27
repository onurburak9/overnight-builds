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
    r = run_call(L({"t":0,"type":"connect"},{"t":1.0,"type":"amd","result":"human"},
                   {"t":2.5,"type":"user","text":"1 2 3 4"},"{oops",
                   {"t":3.5,"type":"user","text":"billing please"},
                   {"t":6.0,"type":"transfer","status":"failed"},
                   {"t":9.0,"type":"transfer","status":"answered"},{"t":10,"type":"end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]
    assert r["interrupts"] == [{"t":2.5,"prompt":"greet_verify"},{"t":3.5,"prompt":"menu"}]

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},
                   {"t":3,"type":"beep"},{"t":30,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["steps"] == ["detect","vm"]
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":30,"type":"end"}),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t":1.0,"do":"hangup"}]
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":30,"type":"end"}))
    assert r["actions"][0] == {"t":6.0,"do":"say","prompt":"voicemail"}

def test_amd_timeout_and_speaks_first():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"user","text":"hello?"},{"t":2,"type":"end"}))
    assert r["amd"] == "human" and r["actions"][0]["t"] == 1.0 and r["outcome"] == "incomplete"
    r = run_call(L({"t":0,"type":"connect"},{"t":10,"type":"end"}))
    assert r["actions"][0] == {"t":3.0,"do":"say","prompt":"greet_verify"}

def test_wrong_pins_and_dtmf():
    evs = [{"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"}]
    t = 3
    for _ in range(3):
        evs.append({"t":t,"type":"user","text":"9999"}); t += 3
    evs.append({"t":30,"type":"end"})
    r = run_call(L(*evs))
    assert r["outcome"] == "verify_failed" and r["hung_up_by"] == "agent"
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify","retry_verify","retry_verify","goodbye",None]
    evs = [{"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"}] + \
          [{"t":3+i*0.3,"type":"dtmf","digit":d} for i,d in enumerate("1234")] + \
          [{"t":5,"type":"dtmf","digit":"3"},{"t":5.5,"type":"user","text":"no thanks"},{"t":20,"type":"end"}]
    r = run_call(L(*evs))
    assert r["verified"] and r["outcome"] == "completed" and r["steps"][-1] == "anything_else"

def test_silence_handoff():
    r = run_call(L({"t":0,"type":"connect"},{"t":0,"type":"amd","result":"human"},{"t":100,"type":"end"},
                   {"t":101,"type":"beep"}))
    # greet 0, retry 7, retry 14, notice 21, transfer 23, timeout 43 -> transfer_failed (front_desk)
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed"
    assert r["errors"] == [(4, "after_end")]

def test_filler_and_lowconf():
    r = run_call(L({"t":0,"type":"connect"},{"t":0,"type":"amd","result":"human"},
                   {"t":0.5,"type":"user","text":"uh"},{"t":1,"type":"user","text":"1234","conf":0.3},
                   {"t":2.5,"type":"user","text":"1234"},{"t":3,"type":"hangup"},{"t":4,"type":"end"}))
    assert r["interrupts"] == [] and r["verified"] and r["outcome"] == "abandoned"

def test_errors():
    r = run_call(["", "# c", '{"t":1,"type":"amd","result":"human"}', '{"t":0,"type":"connect"}',
                  '{"t":1,"type":"connect"}', '{"t":"x","type":"beep"}', '{"t":2,"type":"zz"}',
                  '{"t":2,"type":"amd","result":"x"}', '{"t":0.5,"type":"beep"}',
                  '{"t":2,"type":"transfer","status":"busy"}', '[1]', 5])
    assert r["errors"] == [(3,"before_connect"),(5,"dup_connect"),(6,"bad_t"),(7,"bad_type"),
                           (8,"bad_field"),(9,"out_of_order"),(10,"stray_transfer"),(11,"bad_json"),(12,"bad_json")]
    assert r["outcome"] == "incomplete"
    assert run_call([])["outcome"] == "no_answer"
    print(summary(run_call([])))

def test_silence_after_hours_reprompts():
    # Fix for REVIEW finding 1: silence after `hours` re-prompts, then hands off to front_desk.
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"},
                   {"t":1,"type":"user","text":"1234"},{"t":2,"type":"dtmf","digit":"3"},
                   {"t":100,"type":"end"}))
    got = [(a["t"], a.get("prompt") or a.get("to") or a["do"]) for a in r["actions"]]
    assert got[:6] == [(0.5,"greet_verify"),(1.0,"menu"),(2.0,"hours"),(9.0,"retry_menu"),
                       (16.0,"retry_menu"),(23.0,"transfer_notice")]
    assert got[6] == (25.0, "front_desk")
    assert r["retries"] == 2 and r["steps"] == ["detect","verify","menu","anything_else","menu","transfer"]
