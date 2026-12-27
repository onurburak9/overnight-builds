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
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
                   {"t": 2.5, "type": "user", "text": "1 2 3 4", "conf": 0.9}, "{oops",
                   {"t": 3.5, "type": "user", "text": "billing please"},
                   {"t": 6.0, "type": "transfer", "status": "failed"},
                   {"t": 9.0, "type": "transfer", "status": "answered"},
                   {"t": 10, "type": "end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "user", "text": "leave a message"}, {"t": 4, "type": "beep"},
                   {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["actions"] == [{"t": 1.0, "do": "hangup"}]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}

def test_verify_fail_and_retries():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["amd"] == "human"
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "retry_verify", "retry_verify", "goodbye", None]
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 100, "type": "end"}))
    # greet 1, retry 8, retry 15, handoff 22 -> transfer 24 -> timeout 44 -> transfer_failed
    assert r["retries"] == 2
    assert r["outcome"] == "transfer_failed", r

def test_dtmf_and_menu_hours():
    evs = [{"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"}]
    evs += [{"t": 3.5 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]
    evs += [{"t": 4.0, "type": "dtmf", "digit": "3"}, {"t": 6.5, "type": "user", "text": "uh"},
            {"t": 7, "type": "user", "text": "no thanks"}, {"t": 20, "type": "end"}]
    r = run_call(L(*evs))
    assert r["outcome"] == "completed" and r["verified"]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["actions"][-1] == {"t": 9.0, "do": "hangup"}

def test_errors():
    r = run_call(L("", "# c", {"t": 1, "type": "user", "text": "x"}, {"t": 0, "type": "connect"},
                   {"t": 0, "type": "connect"}, {"t": "a", "type": "beep"}, {"t": 1, "type": "zz"},
                   {"t": 1, "type": "amd", "result": "x"}, {"t": 0.5, "type": "transfer", "status": "busy"},
                   {"t": 0.2, "type": "beep"}, {"t": 5, "type": "end"}, {"t": 6, "type": "beep"}, "[1]", 5))
    assert r["errors"] == [(3, "before_connect"), (5, "dup_connect"), (6, "bad_t"), (7, "bad_type"),
                           (8, "bad_field"), (9, "stray_transfer"), (10, "out_of_order"),
                           (12, "after_end"), (13, "bad_json"), (14, "bad_json")]
    assert r["outcome"] == "incomplete"

def test_no_answer_and_garbage():
    assert run_call([])["outcome"] == "no_answer"
    assert run_call(None)["outcome"] == "no_answer"
    summary(run_call(["{]", "null"]))


# ---- fixer: one test per accepted review finding ---------------------------

C = {"t": 0, "type": "connect"}
H = [C, {"t": 1.0, "type": "amd", "result": "human"}]
HV = H + [{"t": 3.5, "type": "user", "text": "1234"}]
HH = HV + [{"t": 6, "type": "dtmf", "digit": "3"}]
M = [C, {"t": 1.0, "type": "amd", "result": "machine"}]


def U(t, text, **kw):
    return dict({"t": t, "type": "user", "text": text}, **kw)


def D(t, d):
    return {"t": t, "type": "dtmf", "digit": d}


def END(t):
    return {"t": t, "type": "end"}


def prompts(r):
    return [a["prompt"] for a in r["actions"] if a["do"] == "say"]


def test_r1_spoken_pin_forms():
    for text in ["Oh, it's 1234", "I have 2 accounts, the pin is 1234", "one two three four",
                 "it's 12 34"]:
        r = run_call(L(*H, U(3.5, text), END(40)))
        assert r["verified"], text
    r = run_call(L(*H, U(3.5, "one two"), U(4.5, "three four"), END(40)))
    assert r["verified"] and "retry_verify" not in prompts(r)
    r = run_call(L(*H, D(3.5, "1"), D(3.6, "2"), U(4.0, "three four"), END(40)))
    assert r["verified"]
    r = run_call(L(*H, U(3.5, "12345"), END(40)))
    assert not r["verified"] and prompts(r)[1] == "retry_verify"


def test_r2_speech_during_keyed_pin_is_not_a_wrong_pin():
    r = run_call(L(*H, D(3.5, "1"), D(3.6, "2"), U(4.0, "hang on"), D(4.5, "3"), D(4.6, "4"), END(40)))
    assert r["verified"] and "retry_verify" not in prompts(r)
    r = run_call(L(*H, D(3.5, "1"), U(4.0, "zzz", conf=0.2), D(4.5, "2"), D(4.6, "3"), D(4.7, "4"),
                   END(40)))
    assert r["verified"]


def test_r3_low_confidence_after_prompt_is_ignored():
    # greet ends 3.0, no_input deadline 8.0: three blips before it change nothing
    r = run_call(L(*H, U(3.5, "x", conf=0.3), U(6.0, "x", conf=0.3), U(7.5, "x", conf=0.3),
                   U(7.8, "1234"), END(12)))
    assert r["verified"] and r["retries"] == 0 and r["interrupts"] == []


def test_r4_filler_combinations():
    for text in ["uh ok", "um, um", "okay uh", "uh uh", "uh-huh"]:
        r = run_call(L(*H, U(1.5, text), U(3.5, text), END(7.9)))
        assert r["interrupts"] == [] and r["retries"] == 0 and len(r["actions"]) == 1, text


def test_r6_nothing_recorded_after_end():
    r = run_call(L(*M, END(6.0)))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 6.0
    assert all(a["t"] <= 6.0 for a in r["actions"])
    r = run_call(L(*M, {"t": 2, "type": "beep"}, END(6.0)))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 6.0 and r["hung_up_by"] is None
    r = run_call(L(*HH, U(9, "no"), END(9.5)))
    assert r["outcome"] == "completed" and r["ended_at"] == 9.5
    assert r["actions"][-1]["do"] == "say"
    r = run_call(L(*HH, U(9, "no"), END(11)))      # goodbye ends exactly at end
    assert r["actions"][-1] == {"t": 11.0, "do": "hangup"} and r["hung_up_by"] == "agent"


def test_r7_front_desk_retried_once():
    r = run_call(L(*HV, D(6, "0"), {"t": 8.5, "type": "transfer", "status": "busy"},
                   {"t": 9.0, "type": "transfer", "status": "answered"}, END(20)))
    assert [a["to"] for a in r["actions"] if a["do"] == "transfer"] == ["front_desk", "front_desk"]
    assert r["outcome"] == "transferred"
    r = run_call(L(*HV, D(6, "0"), {"t": 8.5, "type": "transfer", "status": "busy"},
                   {"t": 9.0, "type": "transfer", "status": "busy"}, END(20)))
    assert r["outcome"] == "transfer_failed" and prompts(r)[-1] == "transfer_failed"


def test_r9_menu_phrasings():
    def q(text):
        r = run_call(L(*HV, U(6, text), {"t": 8.5, "type": "transfer", "status": "answered"}, END(40)))
        if "hours" in prompts(r):
            return "hours"
        return r["transferred_to"]
    assert q("press 1") == "billing"
    assert q("option two") == "retention"
    assert q("1 please") == "billing"
    assert q("I want my account cancelled") == "retention"
    assert q("canceled") == "retention"
    assert q("can someone tell me your hours") == "hours"
    assert q("talk to someone about billing") == "billing"
    assert q("I don't want to cancel") is None
    assert q("I have 2 accounts") is None


def test_r10_anything_else_answers():
    r = run_call(L(*HH, U(9, "no, I don't need billing"), END(40)))
    assert r["outcome"] == "completed"
    for text in ["thank you", "thanks"]:
        r = run_call(L(*HH, U(9, text), END(40)))
        assert r["outcome"] == "completed", text
    r = run_call(L(*HH, U(9, "yes please"), END(10)))
    assert prompts(r)[-1] == "menu"


def test_r11_beep_before_amd():
    r = run_call(L(C, {"t": 0.8, "type": "beep"}, {"t": 1.0, "type": "amd", "result": "machine"},
                   END(30)))
    assert r["actions"][0] == {"t": 1.0, "do": "say", "prompt": "voicemail"}
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 13.0


def test_r14_pin_length_follows_pin():
    r = run_call(L(*H, D(3.5, "1"), D(3.6, "2"), D(3.7, "3"), END(40)), pin="123")
    assert r["verified"]
    r = run_call(L(*H, U(3.5, "my pin is 123456"), END(40)), pin="123456")
    assert r["verified"]


def test_r15_huge_t_is_bad_t():
    r = run_call(['{"t": 1' + "0" * 400 + ', "type": "connect"}', json.dumps(END(1))])
    assert r["errors"] == [(1, "bad_t")]
    r = run_call(L(C, '{"t": 1, "type": "user", "text": "x", "conf": 1' + "0" * 400 + '}', END(2)))
    assert r["errors"] == [(2, "bad_field")]


def test_r18_summary_with_odd_errors():
    summary({"errors": [5, (1,), "x"], "actions": [{"do": "say"}]})
