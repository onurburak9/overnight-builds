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
                   {"t": 6.0, "type": "transfer", "status": "busy"},
                   {"t": 9.0, "type": "transfer", "status": "answered"},
                   {"t": 9.5, "type": "end"}))
    assert summary(r) == EXAMPLE
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]

def test_voicemail():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 3, "type": "beep"}, {"t": 20, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 15.0
    assert r["actions"][-1] == {"t": 15.0, "do": "hangup"}
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 20, "type": "end"}), leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["ended_at"] == 1.0

def test_beep_timeout():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 30, "type": "end"}))
    assert r["actions"][0] == {"t": 6.0, "do": "say", "prompt": "voicemail"}
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 18.0

def test_silence_handoff():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 4, "type": "end"},))
    assert r["outcome"] == "incomplete"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 100, "type": "end"}))
    p = [(a["t"], a.get("prompt") or a.get("to") or a["do"]) for a in r["actions"]]
    assert p == [(0.5, "greet_verify"), (7.5, "retry_verify"), (14.5, "retry_verify"),
                 (21.5, "transfer_notice"), (23.5, "front_desk"), (43.5, "front_desk"),
                 (63.5, "transfer_failed"), (65.5, "hangup")]
    assert r["outcome"] == "transfer_failed" and r["retries"] == 2

def test_wrong_pins():
    evs = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"}]
    for i in range(3):
        evs.append({"t": 3 + i * 3, "type": "user", "text": "nine nine nine nine"})
    evs.append({"t": 50, "type": "end"})
    r = run_call(L(*evs))
    assert r["outcome"] == "verify_failed" and r["hung_up_by"] == "agent" and r["retries"] == 0

def test_dtmf_pin_and_hours():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.2, "type": "user", "text": "hello?"},
                   *[{"t": 1 + i * 0.2, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
                   {"t": 2.0, "type": "user", "text": "uh", "conf": 0.9},
                   {"t": 2.1, "type": "user", "text": "billing", "conf": 0.3},
                   {"t": 5, "type": "dtmf", "digit": "3"},
                   {"t": 8, "type": "user", "text": "no thanks"},
                   {"t": 20, "type": "end"}))
    assert r["amd"] == "human" and r["verified"]
    assert r["interrupts"] == [{"t": 1.0, "prompt": "greet_verify"}]
    assert r["outcome"] == "completed" and r["ended_at"] == 10.0
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]

def test_errors():
    r = run_call(["", "# c", '{"t": 1, "type": "user", "text": "x"}', '{"t": 0, "type": "connect"}',
                  '{"t": "a", "type": "x"}', '{"t": 1, "type": "zz"}', '{"t": 1, "type": "amd"}',
                  '{"t": 2, "type": "user", "text": "hi"}', '{"t": 1.5, "type": "beep"}',
                  '{"t": 2.5, "type": "transfer", "status": "answered"}', '{"t": 2.6, "type": "connect"}',
                  '{"t": 3, "type": "end"}', '{"t": 4, "type": "beep"}'])
    assert r["errors"] == [(3, "before_connect"), (5, "bad_t"), (6, "bad_type"), (7, "bad_field"),
                           (9, "out_of_order"), (10, "stray_transfer"),
                           (11, "dup_connect"), (13, "after_end")]
    assert run_call([])["outcome"] == "no_answer"
    assert run_call(None)["outcome"] == "no_answer"
    assert run_call([None, 5, b"\xff"])["errors"] == [(1, "bad_json"), (2, "bad_json"), (3, "bad_json")]
    print(summary(run_call([])))

def test_stray_vs_timer():
    # transfer status arriving after the notice timer fired is not stray
    ev = L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
           {"t": 3, "type": "user", "text": "1234"}, {"t": 4, "type": "dtmf", "digit": "0"},
           {"t": 5.5, "type": "transfer", "status": "answered"},
           {"t": 6.5, "type": "transfer", "status": "answered"}, {"t": 7, "type": "end"})
    r = run_call(ev)
    assert r["errors"] == [(5, "stray_transfer")]
    assert r["outcome"] == "transferred" and r["transferred_to"] == "front_desk" and r["ended_at"] == 6.5

def test_hangup_and_no_end():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 1, "type": "hangup"}))
    assert r["outcome"] == "abandoned" and r["hung_up_by"] == "caller"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"}))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 0.5
    print(summary(r))


# ---- fixes after review (see FIX_NOTES.md)
BASE = [{"t": 0, "type": "connect"}, {"t": 0.5, "type": "amd", "result": "human"}]

def run(*evs, **kw):
    return run_call(L(*BASE, *evs), **kw)

def test_huge_numbers_do_not_crash():
    big = int("1" + "0" * 400)
    r = run({"t": big, "type": "beep"}, {"t": 1, "type": "user", "text": "hi", "conf": big},
            {"t": 2, "type": "end"})
    assert r["errors"] == [(3, "bad_t"), (4, "bad_field")]

def test_number_words_in_sentences():
    r = run({"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "hours"},
            {"t": 9, "type": "user", "text": "no, one more thing actually"}, {"t": 9.5, "type": "end"})
    assert [a.get("prompt") for a in r["actions"]][-1] == "menu"
    assert not any(a["do"] == "transfer" for a in r["actions"])
    r = run({"t": 3, "type": "user", "text": "1234"},
            {"t": 6, "type": "user", "text": "I want to cancel, just one thing"}, {"t": 9, "type": "end"})
    assert r["actions"][-1] == {"t": 8.0, "do": "transfer", "to": "retention"}
    assert r["retries"] == 0
    r = run({"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "press one please"},
            {"t": 9, "type": "end"})
    assert {"t": 8.0, "do": "transfer", "to": "billing"} in r["actions"]

def test_filler_strings_ignored():
    for text in ("um, uh", "okay okay", "uh uh", "uh-huh"):
        r = run({"t": 1.0, "type": "user", "text": text}, {"t": 3, "type": "end"})
        assert r["interrupts"] == [] and r["retries"] == 0, text

def test_low_conf_before_amd_is_noise():
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 0.5, "type": "user", "text": "beep boop", "conf": 0.1},
                   {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"

def test_hash_after_keyed_pin():
    r = run(*[{"t": 3.0 + i * 0.05, "type": "dtmf", "digit": d} for i, d in enumerate("1234")],
            {"t": 3.3, "type": "dtmf", "digit": "#"}, {"t": 4, "type": "end"})
    assert r["verified"] and r["retries"] == 0 and r["interrupts"] == []

def test_float_deadlines():
    r = run_call(L({"t": 0.47, "type": "connect"}, {"t": 3.47, "type": "beep"}, {"t": 30, "type": "end"}))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 0.28, "type": "amd", "result": "human"},
                   {"t": 2.28, "type": "dtmf", "digit": "1"}, {"t": 3, "type": "end"}))
    assert r["interrupts"] == []

def test_transfer_status_at_start():
    r = run({"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "billing"},
            {"t": 8.0, "type": "transfer", "status": "answered"}, {"t": 9, "type": "end"})
    assert r["errors"] == [] and r["outcome"] == "transferred" and r["transferred_to"] == "billing"
    # a status exactly at the timeout is still in time
    r = run({"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "billing"},
            {"t": 28.0, "type": "transfer", "status": "answered"}, {"t": 29, "type": "end"})
    assert r["outcome"] == "transferred" and r["transferred_to"] == "billing"

def test_front_desk_retried_once():
    r = run({"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "agent"},
            {"t": 9, "type": "transfer", "status": "busy"}, {"t": 10, "type": "transfer", "status": "busy"},
            {"t": 20, "type": "end"})
    tr = [a["to"] for a in r["actions"] if a["do"] == "transfer"]
    assert tr == ["front_desk", "front_desk"] and r["outcome"] == "transfer_failed"

def test_yes_thanks():
    for text, last in (("yes thanks", "menu"), ("yes, thank you, something else", "menu"),
                       ("no thanks", "goodbye"), ("that's all", "goodbye"),
                       ("nothing more, thanks", "goodbye"), ("no more questions", "goodbye")):
        r = run({"t": 3, "type": "user", "text": "1234"}, {"t": 6, "type": "user", "text": "hours"},
                {"t": 9, "type": "user", "text": text}, {"t": 9.5, "type": "end"})
        assert [a.get("prompt") for a in r["actions"] if a["do"] == "say"][-1] == last, text

def test_spoken_pin_parsing():
    r = run({"t": 3, "type": "user", "text": "one two"}, {"t": 4, "type": "user", "text": "three four"},
            {"t": 5, "type": "end"})
    assert r["verified"]
    r = run({"t": 3, "type": "dtmf", "digit": "1"}, {"t": 3.2, "type": "dtmf", "digit": "2"},
            {"t": 4, "type": "user", "text": "three four"}, {"t": 5, "type": "end"})
    assert r["verified"]
    r = run({"t": 3, "type": "user", "text": "my pin is 1234, calling about 5 things"}, {"t": 5, "type": "end"})
    assert r["verified"]
    # a short PIN with nothing after it is checked after the silence
    r = run({"t": 3, "type": "user", "text": "one two"}, {"t": 9, "type": "end"})
    assert [a.get("prompt") for a in r["actions"]] == ["greet_verify", "retry_verify"] and r["retries"] == 0
