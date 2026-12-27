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
    # greet 0, retry 7, retry 14, notice 21, transfer 23, timeout 43 -> front_desk again, 63 -> failed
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


# ---- fixes from REVIEW.md ------------------------------------------------------------------
import pytest
C = {"t": 0, "type": "connect"}
H = {"t": 1, "type": "amd", "result": "human"}

def U(t, text, conf=None):
    e = {"t": t, "type": "user", "text": text}
    if conf is not None:
        e["conf"] = conf
    return e

def prompts(r):
    return [a.get("prompt") for a in r["actions"] if a["do"] == "say"]

def test_spoken_pin_collects_across_utterances():
    r = run_call(L(C, H, U(3.5, "one two"), U(4, "three four"), {"t": 5, "type": "end"}))
    assert r["verified"] and prompts(r) == ["greet_verify", "menu"]

def test_partial_pin_then_silence_is_a_wrong_pin():
    r = run_call(L(C, H, U(3.5, "one two three"), {"t": 9, "type": "end"}))
    assert prompts(r) == ["greet_verify", "retry_verify"] and r["retries"] == 0
    assert r["actions"][1]["t"] == 8.5

def test_silence_after_hours_reprompts():
    keys = [{"t": 3.5 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("1234")]
    r = run_call(L(C, H, *keys, {"t": 6, "type": "dtmf", "digit": "3"}, {"t": 14, "type": "end"}))
    assert prompts(r) == ["greet_verify", "menu", "hours", "retry_menu"] and r["retries"] == 1

def test_first_words_with_pin_count():
    r = run_call(L(C, U(1, "1234"), {"t": 2, "type": "end"}))
    assert r["amd"] == "human" and r["verified"] and r["interrupts"] == []

def test_noise_before_amd_does_not_decide_human():
    r = run_call(L(C, U(0.5, "uh", 0.1), U(0.7, "hello", 0.2),
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"

def test_huge_integers_get_the_right_code():
    big = "1" + "0" * 400
    assert run_call(['{"t": %s, "type": "connect"}' % big])["errors"] == [(1, "bad_t")]
    r = run_call(L(C, '{"t":1,"type":"user","text":"x","conf":%s}' % big))
    assert r["errors"] == [(2, "bad_field")]

def test_failed_front_desk_transfer_tries_front_desk_once_more():
    r = run_call(L(C, H, U(3.5, "1234"), {"t": 6, "type": "dtmf", "digit": "0"},
                   {"t": 8.5, "type": "transfer", "status": "busy"},
                   {"t": 9, "type": "transfer", "status": "answered"}, {"t": 20, "type": "end"}))
    assert [a.get("to") for a in r["actions"] if a["do"] == "transfer"] == ["front_desk", "front_desk"]
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk"

def test_bad_parameters_raise():
    with pytest.raises(ValueError):
        run_call(L(C, H, U(3.5, "a")), max_retries=None)
    with pytest.raises(ValueError):
        run_call([], no_input=-1)

def test_spoken_key_number_in_menu():
    r = run_call(L(C, H, U(3.5, "1234"), U(6, "press one"), {"t": 9, "type": "end"}))
    assert r["actions"][-1] == {"t": 8.0, "do": "transfer", "to": "billing"}

def test_summary_wide_times_stay_aligned():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 200, "type": "end"}), vm_len=100)
    lines = summary(r).splitlines()
    assert lines[4] == "      t  action    detail"
    assert lines[5] == "  2.000  say       voicemail" and lines[6] == "102.000  hangup"
