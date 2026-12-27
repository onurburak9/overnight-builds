import json
from call_flow import run_call, summary

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

EXPECTED = """CALL SUMMARY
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
              {"t": 2.5, "type": "user", "text": "1 2 3 4"}, "{oops",
              {"t": 3.5, "type": "user", "text": "billing please"},
              {"t": 6.0, "type": "transfer", "status": "failed"},
              {"t": 9.0, "type": "transfer", "status": "answered"}, {"t": 10, "type": "end"})
    r = run_call(lines)
    assert summary(r) == EXPECTED
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0 and r["hung_up_by"] == "agent"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 20, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped"

def test_silence_handoff():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "unknown"
    assert [a.get("prompt", a.get("to")) for a in r["actions"]] == \
        ["greet_verify", "retry_verify", "retry_verify", "transfer_notice", "front_desk"]
    assert r["retries"] == 2 and r["outcome"] == "incomplete"

def test_verify_failed_and_fillers():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "user", "text": "hello"},
                   {"t": 1.0, "type": "user", "text": "uh"},
                   {"t": 1.2, "type": "user", "text": "1111", "conf": 0.3},
                   *[{"t": 3 + i, "type": "dtmf", "digit": "9"} for i in range(4)],
                   {"t": 8, "type": "user", "text": "one one one one"},
                   {"t": 9, "type": "user", "text": "2222"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 11.0
    assert r["interrupts"] == [{"t": 9.0, "prompt": "retry_verify"}]

def test_errors():
    lines = ["", "# c", "[1]", '{"t":"x","type":"connect"}', '{"t":1,"type":"zap"}',
             '{"t":1,"type":"amd"}', '{"t":0,"type":"amd","result":"human"}',
             '{"t":0,"type":"connect"}', '{"t":0,"type":"connect"}',
             '{"t":0.5,"type":"transfer","status":"busy"}', '{"t":0.6,"type":"hangup"}',
             '{"t":0.2,"type":"beep"}', '{"t":1,"type":"end"}', '{"t":2,"type":"beep"}']
    r = run_call(lines)
    assert r["errors"] == [(3, "bad_json"), (4, "bad_t"), (5, "bad_type"), (6, "bad_field"),
                           (7, "before_connect"), (9, "dup_connect"), (10, "stray_transfer"),
                           (12, "out_of_order"), (14, "after_end")]
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    assert run_call([])["outcome"] == "no_answer"
    run_call([None, 5, "{}", '{"t": 1e999, "type": "end"}', "NaN"])

def test_hours_completed():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 1, "type": "dtmf", "digit": "1"}, {"t": 1.1, "type": "dtmf", "digit": "2"},
                   {"t": 1.2, "type": "dtmf", "digit": "3"}, {"t": 1.3, "type": "dtmf", "digit": "4"},
                   {"t": 4, "type": "dtmf", "digit": "3"}, {"t": 7, "type": "user", "text": "no thanks"},
                   {"t": 20, "type": "end"}))
    assert r["outcome"] == "completed" and r["verified"]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["actions"][-1] == {"t": 9.0, "do": "hangup"}
    assert len(r["interrupts"]) == 1


# ---- fixes for REVIEW.md -------------------------------------------------
def C(*evs):
    return L({"t": 0, "type": "connect"}, *evs)

BASE = ({"t": 0, "type": "amd", "result": "human"}, {"t": 3, "type": "user", "text": "1234"})

def test_stray_transfer_moves_no_clock():
    r = run_call(C({"t": 0, "type": "amd", "result": "human"},
                   {"t": 100, "type": "transfer", "status": "answered"},
                   *[{"t": 1.5 + i / 10, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 200, "type": "end"}))
    assert (3, "stray_transfer") in r["errors"]
    assert r["verified"] and r["actions"][1] == {"t": 1.8, "do": "say", "prompt": "menu"}

def test_non_iterable_input():
    for bad in (5, 3.2, object(), None):
        assert run_call(bad)["outcome"] == "no_answer"
    def gen():
        yield '{"t":0,"type":"connect"}'
        raise RuntimeError("boom")
    r = run_call(gen())
    assert r["errors"] == [(2, "bad_json")] and r["outcome"] == "incomplete"

def test_filler_or_noise_in_detect_is_not_human():
    r = run_call(C({"t": 0.5, "type": "user", "text": "uh", "conf": 0.1},
                   {"t": 0.7, "type": "user", "text": "hello there", "conf": 0.2},
                   {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(C({"t": 0.5, "type": "user", "text": "hello?"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "human" and r["actions"][0]["t"] == 0.5

def test_menu_intents():
    def first_route(text):
        r = run_call(C(*BASE, {"t": 6, "type": "user", "text": text}, {"t": 7, "type": "end"}))
        a = r["actions"][2]
        return a["prompt"]
    def queue(text):
        r = run_call(C(*BASE, {"t": 6, "type": "user", "text": text}, {"t": 9, "type": "end"}))
        return [a.get("to") for a in r["actions"] if a["do"] == "transfer"]
    assert queue("I want to close my account") == ["retention"]
    assert queue("open a billing dispute") == ["billing"]
    assert queue("not billing, I want an agent") == ["front_desk"]
    assert queue("one") == ["billing"] and queue("press 2") == ["retention"]
    assert first_route("when do you close") == "hours"
    assert first_route("one more thing") == "retry_menu"

def test_hangup_during_voicemail():
    r = run_call(C({"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 5, "type": "hangup"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["hung_up_by"] == "caller" and r["ended_at"] == 5.0
    r = run_call(C({"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "hangup"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "no_answer" and r["hung_up_by"] == "caller"

def test_beep_before_amd():
    r = run_call(C({"t": 1, "type": "beep"}, {"t": 1.5, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 1.5, "do": "say", "prompt": "voicemail"}
    assert r["ended_at"] == 13.5 and r["outcome"] == "voicemail_left"

def test_error_edges():
    r = run_call(['\ufeff{"t":0,"type":"connect"}', '{"t":%s,"type":"end"}' % ("1" + "0" * 400),
                  '{"t":5,"type":"end"}'])
    assert r["errors"] == [(2, "bad_t")] and r["outcome"] == "incomplete"

def test_summary_robust_and_wide_times():
    for bad in ({"interrupts": "x"}, {"actions": [1]}, None, 5, {"errors": [7], "actions": [{"t": "z"}]}):
        assert summary(bad).startswith("CALL SUMMARY")
    r = run_call(C({"t": 0, "type": "amd", "result": "human"}, {"t": 150, "type": "end"}),
                 transfer_timeout=100)
    rows = summary(r).splitlines()[4:]
    assert len({row.index(row.split()[1]) for row in rows}) == 1   # action column lines up
    assert rows[0] == "      t  action    detail" and rows[1] == "  0.000  say       greet_verify"
    assert rows[-1] == "125.000  hangup"
