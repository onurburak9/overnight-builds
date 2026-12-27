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
    lines = L({"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
              {"t": 2.5, "type": "user", "text": "1 2 3 4", "conf": 0.9}, "{oops",
              {"t": 3.5, "type": "user", "text": "billing please"},
              {"t": 6.0, "type": "transfer", "status": "failed"},
              {"t": 7.0, "type": "transfer", "status": "answered"},
              {"t": 9.0, "type": "end"})
    r = run_call(lines)
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}, {"t": 3.5, "prompt": "menu"}]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0 and r["hung_up_by"] == "agent"
    assert r["steps"] == ["detect", "vm"]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]

def test_no_beep_timeout():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}

def test_speaks_first_and_amd_timeout():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"},
                   {"t": 20, "type": "end"}))
    assert r["amd"] == "human" and r["actions"][0]["t"] == 0.5
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 3.2, "type": "end"}))
    assert r["actions"][0] == {"t": 3.0, "do": "say", "prompt": "greet_verify"}
    assert r["outcome"] == "incomplete"

def test_wrong_pins():
    evs = [{"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}]
    for i, t in enumerate((4, 7, 10)):
        evs.append({"t": t, "type": "user", "text": "nine nine nine nine"})
    evs.append({"t": 30, "type": "end"})
    r = run_call(L(*evs))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 12.0
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "retry_verify", "retry_verify", "goodbye", None]

def test_silence_handoff():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 60, "type": "end"}))
    # greet 1, retry 8, retry 15, notice 22, transfer 24, timeout 44 -> front_desk already: failed
    assert [a.get("prompt", a.get("to")) for a in r["actions"]][:5] == [
        "greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"]
    assert r["retries"] == 2 and r["outcome"] == "transfer_failed"

def test_dtmf_hours_and_done():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   *[{"t": 3.1 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 4, "type": "user", "text": "uh", "conf": 0.9},
                   {"t": 4.2, "type": "user", "text": "cancel", "conf": 0.3},
                   {"t": 5.5, "type": "dtmf", "digit": "3"},
                   {"t": 8, "type": "user", "text": "no thanks"},
                   {"t": 20, "type": "end"}))
    assert r["outcome"] == "completed" and r["verified"] and r["ended_at"] == 10.0
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["interrupts"] == []

def test_errors():
    lines = ["", "# c", "[1]", '{"type":"connect"}', '{"t":0,"type":"zap"}',
             '{"t":0,"type":"amd","result":"x"}', '{"t":1,"type":"amd","result":"human"}',
             '{"t":1,"type":"connect"}', '{"t":2,"type":"connect"}', '{"t":1,"type":"beep"}',
             '{"t":3,"type":"transfer","status":"busy"}', '{"t":4,"type":"connect"}',
             '{"t":5,"type":"end"}', '{"t":6,"type":"beep"}', 7]
    r = run_call(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
                           (7, "before_connect"), (9, "dup_connect"),
                           (11, "stray_transfer"), (12, "dup_connect"), (14, "after_end"),
                           (15, "bad_json")]
    assert "errors:" in summary(r)

def test_no_answer_and_empty():
    assert run_call([])["outcome"] == "no_answer"
    r = run_call(L({"t": 5, "type": "end"}))
    assert r["outcome"] == "no_answer"
    assert "\nerrors:" not in summary(r)

def test_abandoned():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "hangup"}, {"t": 3, "type": "end"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller" and r["ended_at"] == 2.0

def test_out_of_order_and_interrupt_filters():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 0.5, "type": "beep"},
                   {"t": 1.5, "type": "user", "text": "ok"},
                   {"t": 2.0, "type": "user", "text": "1234", "conf": 0.5},
                   {"t": 2.5, "type": "user", "text": "one two three four"},
                   {"t": 3.0, "type": "dtmf", "digit": "0"},
                   {"t": 5.0, "type": "transfer", "status": "answered"},
                   {"t": 6.0, "type": "hangup"}, {"t": 7, "type": "end"}))
    assert r["errors"] == [(3, "out_of_order")]
    assert r["interrupts"] == [{"t": 2.5, "prompt": "greet_verify"}, {"t": 3.0, "prompt": "menu"}]
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"
    assert r["hung_up_by"] == "caller" and r["ended_at"] == 6.0

def test_never_crashes():
    import random
    rnd = random.Random(1)
    vals = ['{"t":%s,"type":"%s"%s}' % (rnd.choice(["0", "1.5", "-1", '"x"', "1e999", "null"]),
            rnd.choice(["connect", "amd", "user", "dtmf", "transfer", "hangup", "end", "beep", "q"]),
            rnd.choice(["", ',"result":"machine"', ',"text":5', ',"text":"no","conf":2',
                        ',"digit":"12"', ',"status":"busy"', ',"result":"human"'])) for _ in range(500)]
    for i in range(200):
        run_call(rnd.sample(vals, 15))
        summary(run_call(rnd.sample(vals, 15)))

def test_fix_huge_int_does_not_crash():
    big = "9" * 400
    r = run_call(['{"t":0,"type":"connect"}', '{"t":%s,"type":"connect"}' % big, '{"t":5,"type":"end"}'])
    assert r["errors"] == [(2, "bad_t")]
    r = run_call(['{"t":0,"type":"connect"}',
                  '{"t":1,"type":"user","text":"hi","conf":%s}' % big, '{"t":5,"type":"end"}'])
    assert r["errors"] == [(2, "bad_field")]

def test_fix_filler_prefixed_pin():
    for text in ("uh 1 2 3 4", "ok 1234"):
        r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                       {"t": 3, "type": "user", "text": text}, {"t": 20, "type": "end"}))
        assert r["verified"] and r["actions"][1] == {"t": 3.0, "do": "say", "prompt": "menu"}
    # pure filler is still ignored and does not interrupt
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 1, "type": "user", "text": "uh, ok"}, {"t": 3, "type": "end"}))
    assert r["interrupts"] == [] and not r["verified"]
