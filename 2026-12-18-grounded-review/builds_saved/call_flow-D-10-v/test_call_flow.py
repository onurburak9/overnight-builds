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
        '{"t":0.5,"type":"connect"}', '{"t":0.2,"type":"beep"}',
        '{"t":1,"type":"transfer","status":"busy"}','{"t":2,"type":"end"}',
        '{"t":3,"type":"beep"}', None, "[1]"])
    assert r["errors"] == [(4,"bad_t"),(5,"bad_type"),(6,"bad_field"),(7,"dup_connect"),
        (8,"out_of_order"),(9,"stray_transfer"),(11,"after_end"),(12,"bad_json"),(13,"bad_json")]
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
