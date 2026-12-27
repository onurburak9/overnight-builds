import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXAMPLE = L({"t": 0, "type": "connect"}, {"t": 1.0, "type": "amd", "result": "human"},
            "# comment", "{bad", "",
            {"t": 2.5, "type": "user", "text": "1 2 3 4"},
            {"t": 3.5, "type": "user", "text": "billing please"},
            {"t": 6.0, "type": "transfer", "status": "busy"},
            {"t": 9.0, "type": "transfer", "status": "answered"},
            {"t": 12.0, "type": "end"})

def test_example_summary():
    r = run_call(EXAMPLE)
    assert summary(r) == """CALL SUMMARY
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
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 2, "type": "amd", "result": "machine"},
                   {"t": 4, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 16.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 2, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 7.0, "do": "say", "prompt": "voicemail"}
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 2, "type": "amd", "result": "machine"}),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"

def test_verify_failed_and_retries():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello?"},
                   {"t": 3, "type": "user", "text": "1111"}, {"t": 6, "type": "user", "text": "2222"},
                   {"t": 9, "type": "user", "text": "3333"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 11.0
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "retry_verify", "retry_verify", "goodbye", None]

def test_silence_handoff():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 30, "type": "end"}))
    ps = [a.get("prompt") or a.get("to") for a in r["actions"]]
    assert ps == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"]
    assert r["retries"] == 2 and r["amd"] == "unknown" and r["outcome"] == "incomplete"

def test_hours_dtmf_errors():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   *[{"t": 3 + i * 0.2, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 5, "type": "dtmf", "digit": "3"},
                   {"t": 6, "type": "user", "text": "uh"},
                   {"t": 6.5, "type": "user", "text": "billing", "conf": 0.3},
                   {"t": 8, "type": "user", "text": "no thanks"},
                   {"t": 7, "type": "beep"}, {"t": 9, "type": "transfer", "status": "busy"},
                   {"t": 9, "type": "connect"}, {"t": 9.5, "type": "bogus"}, {"t": "x", "type": "end"},
                   {"t": 10, "type": "user"}, {"t": 20, "type": "end"}, {"t": 21, "type": "end"}))
    assert r["outcome"] == "completed" and r["hung_up_by"] == "agent" and r["ended_at"] == 10.0
    assert r["errors"] == [(11, "out_of_order"), (12, "stray_transfer"), (13, "dup_connect"),
                           (14, "bad_type"), (15, "bad_t"), (16, "bad_field"), (18, "after_end")]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    print(summary(r))

def test_never_crash():
    for junk in [None, [], [1, None, "[]", '{"t": -1, "type": "end"}'], "a\nb", [b"{}"]]:
        r = run_call(junk); summary(r)
    assert run_call([])["outcome"] == "no_answer"
    r = run_call(L({"t": 1, "type": "user", "text": "hi"}, {"t": 2, "type": "end"}))
    assert r["outcome"] == "no_answer" and r["errors"] == [(1, "before_connect")]

def test_abandoned_and_transfer_failed():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 2, "type": "hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 4, "type": "dtmf", "digit": "1"}, {"t": 4.1, "type": "dtmf", "digit": "2"},
                   {"t": 4.2, "type": "dtmf", "digit": "3"}, {"t": 4.3, "type": "dtmf", "digit": "4"},
                   {"t": 5, "type": "dtmf", "digit": "0"}, {"t": 8, "type": "transfer", "status": "failed"},
                   {"t": 30, "type": "end"}))
    assert r["outcome"] == "transfer_failed" and r["ended_at"] == 10.0 and r["transferred_to"] is None


# ---- fixer: review findings -------------------------------------------
B = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"}]
V = B + [{"t": 3, "type": "user", "text": "1234"}]

def U(t, text, **k):
    return dict(t=t, type="user", text=text, **k)

def prompts(r):
    return [a.get("prompt") or a.get("to") or a["do"] for a in r["actions"]]

def test_spoken_pin_attempts():
    r = run_call(L(*B, U(1, "Oh."), {"t": 4, "type": "end"}))
    assert r["interrupts"] == [] and prompts(r) == ["greet_verify"]
    assert run_call(L(*B, U(1, "oh it's 1234"), {"t": 4, "type": "end"}))["verified"]
    assert run_call(L(*B, U(1, "one two three for"), {"t": 4, "type": "end"}))["verified"]
    for txt in ["I have two kids", "hold on one second", "oh sorry"]:
        r = run_call(L(*B, U(3, txt), U(6, txt), U(9, txt), {"t": 30, "type": "end"}))
        assert r["outcome"] != "verify_failed" and r["transferred_to"] is None
        assert prompts(r)[:4] == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice"]
    r = run_call(L(*B, {"t": 3, "type": "dtmf", "digit": "1"}, {"t": 3.5, "type": "dtmf", "digit": "2"},
                   U(4, "three four"), {"t": 10, "type": "end"}))
    assert r["verified"]

def test_menu_phrasings():
    cases = {"I want to close my account": "retention", "open a ticket about my bill": "billing",
             "can someone help with my bill": "billing", "I don't want to cancel, just billing": "billing",
             "I want a person": "front_desk"}
    for txt, q in cases.items():
        r = run_call(L(*V, U(6, txt), {"t": 9, "type": "transfer", "status": "answered"}))
        assert r["transferred_to"] == q, txt
    r = run_call(L(*V, U(6, "when do you close"), {"t": 7, "type": "end"}))
    assert prompts(r)[-1] == "hours"

def test_hours_silence_reprompts():
    r = run_call(L(*V, U(6, "hours"), {"t": 40, "type": "end"}))
    assert prompts(r)[2:] == ["hours", "retry_menu", "retry_menu", "transfer_notice", "front_desk"]
    assert r["retries"] == 2
    r = run_call(L(*V, U(6, "hours"), U(8.5, "thank you"), {"t": 40, "type": "end"}))
    assert r["outcome"] == "completed" and prompts(r)[-2:] == ["goodbye", "hangup"]

def test_wrong_pins_count_toward_max_retries():
    r = run_call(L(*B, U(1, "1111"), U(2, "2222"), {"t": 60, "type": "end"}))
    assert prompts(r)[:5] == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"]
    assert r["retries"] == 2

def test_filler_and_low_conf_during_amd():
    for ev in [U(0.5, "uh", conf=1.0), U(0.5, "hello", conf=0.1)]:
        r = run_call(L({"t": 0, "type": "connect"}, ev, {"t": 4, "type": "end"}))
        assert r["amd"] == "unknown" and r["actions"][0]["t"] == 3.0

def test_beep_before_amd():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "beep"},
                   {"t": 1.5, "type": "amd", "result": "machine"}, {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 1.5, "do": "say", "prompt": "voicemail"}
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 13.5

def test_huge_numbers_and_bad_params():
    big = "9" * 400
    assert run_call(['{"t": %s, "type": "connect"}' % big])["errors"] == [(1, "bad_t")]
    r = run_call(['{"t": 0, "type": "connect"}', '{"t": 1, "type": "user", "text": "x", "conf": %s}' % big])
    assert r["errors"] == [(2, "bad_field")]
    summary(run_call(L(*B), max_retries=None, no_input="x", pin=None))

def test_summary_wide_times():
    r = run_call(L(*V, U(6, "hours"), U(8.5, "no"), {"t": 300, "type": "end"}), prompt_len=100)
    out = summary(r).splitlines()
    head = out.index("      t  action    detail")
    assert out[head + 1] == "  0.500  say       greet_verify"
    assert out[-1] == "108.500  hangup"
