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


# ---- regression tests for the review findings (fix stage) ----
C0 = {"t": 0, "type": "connect"}
H = {"t": 0.5, "type": "amd", "result": "human"}
PIN = [{"t": 3.0 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]

def says(r):
    return [a["prompt"] for a in r["actions"] if a["do"] == "say"]

def transfers(r):
    return [a["to"] for a in r["actions"] if a["do"] == "transfer"]

def after_hours(text, t=6.5):
    return run_call(L(C0, H, *PIN, {"t": 6, "type": "dtmf", "digit": "3"},
                      {"t": t, "type": "user", "text": text}, {"t": t + 2.5, "type": "end"}))

def in_menu(text):
    return run_call(L(C0, H, *PIN, {"t": 4, "type": "user", "text": text},
                      {"t": 6.5, "type": "end"}))

def test_f1_huge_ints_do_not_crash():
    big = "1" + "0" * 400
    r = run_call(['{"t": %s, "type": "connect"}' % big])
    assert r["errors"] == [(1, "bad_t")]
    r = run_call(L(C0, '{"t": 1, "type": "user", "text": "hi", "conf": %s}' % big))
    assert r["errors"] == [(2, "bad_field")]

def test_f2_intent_matching():
    r = after_hours("yes, one more thing")
    assert transfers(r) == [] and says(r)[-1] == "menu"
    r = after_hours("no, nothing about my bill")
    assert transfers(r) == [] and r["outcome"] == "completed" and says(r)[-1] == "goodbye"
    assert transfers(in_menu("I want to open a billing dispute")) == ["billing"]
    assert transfers(in_menu("not cancel, I have a billing question")) == ["billing"]
    assert transfers(in_menu("no I said cancel")) == ["retention"]
    assert transfers(in_menu("when are you open")) == [] and "hours" in says(in_menu("when are you open"))
    assert transfers(in_menu("press two")) == ["retention"]
    assert transfers(in_menu("zero")) == ["front_desk"]
    r = after_hours("ok thanks")
    assert r["outcome"] == "completed" and "retry_menu" not in says(r)

def test_f3_silence_after_hours_reprompts():
    r = run_call(L(C0, H, *PIN, {"t": 6, "type": "dtmf", "digit": "3"}, {"t": 30, "type": "end"}))
    assert says(r)[:4] == ["greet_verify", "menu", "hours", "retry_menu"]
    assert r["retries"] >= 1

def test_f4_wrong_pins_count_toward_max_retries():
    r = run_call(L(C0, H, {"t": 3, "type": "user", "text": "1111"},
                   {"t": 5.5, "type": "user", "text": "2222"}, {"t": 200, "type": "end"}))
    assert says(r).count("retry_verify") == 2 and r["retries"] == 2
    assert transfers(r)[0] == "front_desk"
    # three wrong PINs still end the call
    r = run_call(L(C0, H, *[{"t": t, "type": "user", "text": "9999"} for t in (3, 6, 9)],
                   {"t": 50, "type": "end"}))
    assert r["outcome"] == "verify_failed"

def test_f6_noise_during_detect_is_not_human():
    r = run_call(L(C0, {"t": 0.5, "type": "user", "text": "uh", "conf": 0.1},
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(L(C0, {"t": 0.5, "type": "user", "text": "", "conf": 0.9},
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "machine"
    r = run_call(L(C0, {"t": 0.5, "type": "user", "text": "hello?"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "human"

def test_f7_spoken_pin_parsing():
    for text in ("one two three for", "twelve thirty four", "1 2 3 4", "my pin is one two three four"):
        r = run_call(L(C0, H, {"t": 3, "type": "user", "text": text}, {"t": 4, "type": "end"}))
        assert r["verified"], text
    r = run_call(L(C0, H, {"t": 3, "type": "user", "text": "one oh three four"},
                   {"t": 4, "type": "end"}), pin="1034")
    assert r["verified"]
    # a partial is a no-match (re-prompt), not a wrong PIN
    ev = [C0, H] + [{"t": t, "type": "user", "text": "12"} for t in (3, 6)] + \
         [{"t": 9, "type": "user", "text": "1234"}, {"t": 10, "type": "end"}]
    r = run_call(L(*ev), max_retries=5)
    assert r["verified"]

def test_f8_hangup_during_voicemail_is_abandoned():
    r = run_call(L(C0, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 4, "type": "hangup"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"

def test_f9_beep_before_amd():
    r = run_call(L(C0, {"t": 1, "type": "beep"}, {"t": 2, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 2.0, "do": "say", "prompt": "voicemail"}
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0

def test_f13_summary_columns_stay_aligned():
    r = run_call(L(C0, {"t": 200, "type": "end"}))
    lines = summary(r).splitlines()
    head = lines[4]
    rows = [l for l in lines[5:] if l[:1] in " 0123456789"]
    assert head.index("action") == rows[-1].index("hangup") == rows[0].index("say")
