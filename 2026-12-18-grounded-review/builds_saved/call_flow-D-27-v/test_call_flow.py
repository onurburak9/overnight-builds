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
                   {"t":3.5,"type":"user","text":"billing please"},
                   {"t":6.0,"type":"transfer","status":"busy"},
                   {"t":9.0,"type":"transfer","status":"answered"},
                   {"t":10,"type":"end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect","verify","menu","transfer"]
    assert r["interrupts"] == [{"t":2.5,"prompt":"greet_verify"},{"t":3.5,"prompt":"menu"}]

def test_amd_timeout_and_silence_handoff():
    r = run_call(L({"t":0,"type":"connect"},{"t":40,"type":"end"}))
    says = [a.get("prompt") for a in r["actions"] if a["do"]=="say"]
    assert says == ["greet_verify","retry_verify","retry_verify","transfer_notice"]
    assert r["actions"][0]["t"] == 3.0 and r["actions"][1]["t"] == 10.0
    assert r["actions"][-1] == {"t":26.0,"do":"transfer","to":"front_desk"}
    assert r["outcome"] == "incomplete" and r["retries"] == 2 and r["amd"] == "unknown"
    # transfer timeout at 46, no fallback for front_desk -> transfer_failed, hangup at 48
    r = run_call(L({"t":0,"type":"connect"},{"t":200,"type":"end"}))
    assert r["outcome"] == "transfer_failed" and r["ended_at"] == 48.0 and r["hung_up_by"] == "agent"

def test_voicemail():
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},
                   {"t":4,"type":"beep"},{"t":30,"type":"end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0
    assert r["steps"] == ["detect","vm"]
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},
                   {"t":30,"type":"end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t":2.0,"do":"hangup"}]
    r = run_call(L({"t":0,"type":"connect"},{"t":2,"type":"amd","result":"machine"},
                   {"t":30,"type":"end"}))
    assert r["actions"][0] == {"t":7.0,"do":"say","prompt":"voicemail"}

def test_verify_failed_and_dtmf():
    ev = [{"t":0,"type":"connect"},{"t":0.5,"type":"user","text":"hello?"}]
    for i,t in enumerate((3,6,9)):
        ev.append({"t":t,"type":"user","text":"9999"})
    ev.append({"t":50,"type":"end"})
    r = run_call(L(*ev))
    assert r["outcome"] == "verify_failed" and r["amd"] == "human"
    assert r["actions"][-2]["prompt"] == "goodbye" and r["actions"][-1] == {"t":11.0,"do":"hangup"}
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   *[{"t":3+i*0.2,"type":"dtmf","digit":d} for i,d in enumerate("1234")],
                   {"t":5,"type":"dtmf","digit":"3"},{"t":9,"type":"user","text":"no thanks"},
                   {"t":20,"type":"end"}))
    assert r["verified"] and r["outcome"] == "completed" and r["steps"][-1] == "anything_else"

def test_filler_lowconf_and_errors():
    r = run_call(L("", "# c", {"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":1.5,"type":"user","text":"uh"},{"t":1.6,"type":"user","text":"1234","conf":0.3},
                   {"t":0.5,"type":"beep"},{"t":"x","type":"beep"},{"t":2,"type":"nope"},
                   {"t":2,"type":"amd","result":"x"},{"t":2,"type":"connect"},
                   {"t":2,"type":"transfer","status":"busy"},{"t":3.5,"type":"user","text":"1234"},
                   {"t":4,"type":"hangup"},{"t":5,"type":"end"},{"t":6,"type":"user","text":"x"}, 5, "[]"))
    assert r["interrupts"] == []
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    assert r["errors"] == [(7,"out_of_order"),(8,"bad_t"),(9,"bad_type"),(10,"bad_field"),
                           (11,"dup_connect"),(12,"stray_transfer"),(16,"after_end"),(17,"bad_json"),(18,"bad_json")]
    assert run_call([])["outcome"] == "no_answer"
    assert run_call(L({"t":1,"type":"user","text":"hi"}))["errors"] == [(1,"before_connect")]

def test_huge_int_t_and_conf_do_not_crash():
    big = "1" + "0" * 400
    r = run_call(['{"t": 0, "type": "connect"}', '{"t": %s, "type": "connect"}' % big,
                  '{"t": 1, "type": "user", "text": "hi", "conf": %s}' % big])
    assert r["errors"] == [(2, "bad_t"), (3, "bad_field")]

def test_silence_after_hours_reprompts():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   *[{"t":2+i*0.1,"type":"dtmf","digit":d} for i,d in enumerate("1234")],
                   {"t":5,"type":"dtmf","digit":"3"},{"t":60,"type":"end"}))
    says = [(a["t"], a.get("prompt")) for a in r["actions"] if a["do"] == "say"]
    assert says[2:6] == [(5.0,"hours"),(12.0,"retry_menu"),(19.0,"retry_menu"),(26.0,"transfer_notice")]
    assert r["retries"] == 2 and {"t":28.0,"do":"transfer","to":"front_desk"} in r["actions"]
    assert "goodbye" not in [p for _, p in says]
