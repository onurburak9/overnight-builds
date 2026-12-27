import json, random
from call_flow import run_call, summary

def L(*evs):
    return [json.dumps(e) if isinstance(e, dict) else e for e in evs]

def test_happy_billing():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"human"},
                   {"t":3.5,"type":"user","text":"one two three four"},
                   {"t":6,"type":"user","text":"my bill please"},
                   {"t":8.5,"type":"transfer","status":"answered"}))
    assert r["outcome"] == "transferred" and r["transferred_to"] == "billing"
    assert r["steps"] == ["detect","verify","menu","transfer"]
    assert r["verified"] and r["amd"] == "human" and r["ended_at"] == 8.5
    assert r["actions"][-1] == {"t":8.0,"do":"transfer","to":"billing"}

def test_amd_timeout_and_late_beep():
    r = run_call(L({"t":0,"type":"connect"},{"t":4,"type":"beep"},{"t":5,"type":"user","text":"x"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0
    assert r["actions"][0] == {"t":3.0,"do":"say","prompt":"greet_verify"}
    assert r["errors"] == [(3,"after_end")] and r["interrupts"] == []

def test_vm_beep_timer():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":20,"type":"end"}))
    assert r["outcome"] == "voicemail_left"
    assert r["actions"] == [{"t":6.0,"do":"say","prompt":"voicemail"},{"t":18.0,"do":"hangup"}]
    assert r["errors"] == []

def test_skip_vm():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"beep"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["hung_up_by"] == "agent" and r["steps"] == ["detect"]

def test_barge_in_and_filler():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"user","text":"hello"},
                   {"t":1.5,"type":"user","text":"um ok"},{"t":2,"type":"dtmf","digit":"1"},
                   {"t":2.5,"type":"dtmf","digit":"2"},{"t":2.6,"type":"dtmf","digit":"3"},{"t":2.7,"type":"dtmf","digit":"4"}))
    assert r["interrupts"] == [{"t":2.0,"prompt":"greet_verify"}]
    assert r["verified"] and r["steps"][-1] == "menu"

def test_no_input_escalation():
    r = run_call(L({"t":0,"type":"connect"},{"t":0.5,"type":"amd","result":"human"},{"t":100,"type":"end"}))
    # 0.5 greet ends 2.5 -> 7.5 miss, 9.5->14.5 retry... third miss -> transfer
    assert r["retries"] == 3 and r["steps"][-1] == "transfer"
    assert r["outcome"] == "transfer_failed"

def test_fallback():
    r = run_call(L({"t":0,"type":"connect"},{"t":0,"type":"dtmf","digit":"5"},
                   {"t":0.5,"type":"user","text":"1234"},{"t":3,"type":"dtmf","digit":"2"},
                   {"t":4,"type":"transfer","status":"busy"},{"t":5,"type":"transfer","status":"busy"},
                   {"t":6,"type":"transfer","status":"answered"}))
    assert r["errors"] == [(5,"stray_transfer")]
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"

def test_errors():
    r = run_call(["", "# c", "nope", "[1]", '{"t":true,"type":"connect"}', '{"t":1e400,"type":"connect"}',
                  '{"t":' + "9"*400 + ',"type":"connect"}', '{"t":1,"type":"x"}', '{"t":5,"type":"connect"}',
                  '{"t":4,"type":"amd","result":"human"}', '{"t":6,"type":"user","text":1}',
                  '{"t":6,"type":"user","text":"a","conf":NaN}', '{"t":6,"type":"dtmf","digit":"12"}'])
    assert r["errors"] == [(3,"bad_json"),(4,"bad_json"),(5,"bad_t"),(6,"bad_t"),(7,"bad_t"),(8,"bad_type"),
                           (10,"out_of_order"),(11,"bad_field"),(12,"bad_field"),(13,"bad_field")]
    assert r["outcome"] == "incomplete"

def test_before_connect():
    r = run_call(L({"t":0,"type":"amd","result":"human"},{"t":1,"type":"hangup"},"junk"))
    assert r["outcome"] == "no_answer" and r["hung_up_by"] == "caller" and r["ended_at"] == 1.0
    assert r["errors"] == [(1,"before_connect"),(3,"after_end")]
    assert run_call([])["outcome"] == "no_answer"

def test_hours_anything_else():
    r = run_call(L({"t":0,"type":"connect"},{"t":0,"type":"amd","result":"human"},
                   {"t":2,"type":"user","text":"1 2 3 4"},{"t":4,"type":"dtmf","digit":"3"},
                   {"t":6,"type":"user","text":"what hours are you open"},{"t":8,"type":"user","text":"yes"},
                   {"t":10,"type":"user","text":"no thanks bye"}))
    assert r["steps"] == ["detect","verify","menu","anything_else","menu"]
    assert r["outcome"] == "completed" and r["ended_at"] == 12.0

def test_anything_else_timeout():
    r = run_call(L({"t":0,"type":"connect"},{"t":0,"type":"amd","result":"human"},
                   {"t":2,"type":"user","text":"1234"},{"t":4,"type":"dtmf","digit":"3"},{"t":11,"type":"end"}))
    assert r["outcome"] == "completed" and r["actions"][-1] == {"t":13.0,"do":"hangup"}

def test_wrong_pin():
    r = run_call(L({"t":0,"type":"connect"},{"t":0,"type":"amd","result":"human"},
                   {"t":2,"type":"user","text":"1111"},{"t":4,"type":"dtmf","digit":"#"},
                   {"t":6,"type":"dtmf","digit":"9"},{"t":20,"type":"end"}))
    assert r["outcome"] == "verify_failed" and r["retries"] == 0 and r["ended_at"] == 13.0

def test_fuzz():
    rnd = random.Random(1)
    pool = ['{"t":%s,"type":"%s","result":"human","text":"one two three four","digit":"1","status":"busy"}',
            "{", "", "null", '{"t":-1}']
    types = ["connect","amd","beep","user","dtmf","transfer","hangup","end"]
    for _ in range(3000):
        lines = []
        t = 0
        for _ in range(rnd.randint(0, 15)):
            t += rnd.choice([0, 0.5, 2, 7])
            p = rnd.choice(pool)
            lines.append(p % (t, rnd.choice(types)) if "%s" in p else p)
        summary(run_call(lines, max_retries=rnd.randint(0,3), prompt_len=rnd.choice([0,2]), no_input=rnd.choice([0,5])))

def test_summary():
    r = run_call(L({"t":0,"type":"connect"},{"t":1,"type":"amd","result":"machine"},{"t":2,"type":"beep"},"x"))
    s = summary(r)
    assert s == ("CALL SUMMARY\noutcome: voicemail_left\namd: machine  verified: no  retries: 0  interrupts: 0  errors: 1\n"
                 "ended: 14.000  by: agent\n     t  action    detail\n 2.000  say       voicemail\n14.000  hangup\nerrors:\n  line 4: after_end")
