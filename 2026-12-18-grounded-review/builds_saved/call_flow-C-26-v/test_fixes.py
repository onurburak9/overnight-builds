import json
from call_flow import run_call, summary

C = {"t": 0, "type": "connect"}
H = {"t": 0, "type": "amd", "result": "human"}


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def to(r):
    return [a.get("to") for a in r["actions"] if a["do"] == "transfer"]


def test_huge_int_no_crash():
    big = "9" * 400
    r = run_call(L(C, '{"t":%s,"type":"end"}' % big))
    assert (2, "bad_t") in r["errors"]
    r = run_call(L(C, H, '{"t":1,"type":"user","text":"hi","conf":%s}' % big))
    assert (3, "bad_field") in r["errors"]


def test_menu_number_words_in_sentences():
    base = [C, H, {"t": 1, "type": "user", "text": "1234"}]

    def call(*evs):
        return run_call(L(*base, *evs, {"t": 7, "type": "transfer", "status": "answered"}))
    r = call({"t": 4, "type": "user", "text": "I have two questions about my bill"})
    assert to(r)[0] == "billing"
    r = run_call(L(*base, {"t": 4, "type": "user", "text": "one question about your hours"}))
    assert r["steps"][-1] == "anything_else"
    r = call({"t": 4, "type": "user", "text": "I don't want to cancel, just billing"})
    assert to(r)[0] == "billing"
    # A bare spoken key still works.
    r = call({"t": 4, "type": "user", "text": "press two please"})
    assert to(r)[0] == "retention"
    r = call({"t": 4, "type": "user", "text": "two"})
    assert to(r)[0] == "retention"


def test_log_ends_during_voicemail_is_incomplete():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 5, "type": "end"}))
    assert r["outcome"] == "incomplete" and r["ended_at"] == 5.0
    assert r["actions"][-1]["do"] == "say"  # no hangup after the log ended
    # Played to the end inside the log: still voicemail_left.
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 14, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14.0


def test_filler_or_noise_during_detect_not_human():
    r = run_call(L(C, {"t": 0.5, "type": "user", "text": "uh", "conf": 0.9},
                   {"t": 0.9, "type": "amd", "result": "machine"}))
    assert r["amd"] == "machine"
    r = run_call(L(C, {"t": 0.5, "type": "user", "text": "hello there", "conf": 0.1},
                   {"t": 0.9, "type": "amd", "result": "machine"}))
    assert r["amd"] == "machine"
    r = run_call(L(C, {"t": 0.5, "type": "user", "text": "hello", "conf": 0.9}))
    assert r["amd"] == "human" and r["actions"][0] == {"t": 0.5, "do": "say", "prompt": "greet_verify"}
    r = run_call(L(C, {"t": 0.5, "type": "dtmf", "digit": "1"}))
    assert r["amd"] == "human"


def test_spoken_pin_in_pieces_and_hash():
    r = run_call(L(C, H, {"t": 3, "type": "user", "text": "one two"},
                   {"t": 3.5, "type": "user", "text": "three four"}))
    assert r["verified"] and r["retries"] == 0
    r = run_call(L(C, H, {"t": 3, "type": "dtmf", "digit": "1"}, {"t": 3.2, "type": "user", "text": "2 3 4"}))
    assert r["verified"]
    # '#' submits a short entry: a wrong PIN, re-prompted at once.
    r = run_call(L(C, H, *[{"t": 3 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("123#")]))
    assert {"t": 3.3, "do": "say", "prompt": "retry_verify"} in r["actions"]
    # A partial entry then silence counts as a wrong PIN attempt.
    r = run_call(L(C, H, *[{"t": 3 + i * 0.1, "type": "dtmf", "digit": d} for i, d in enumerate("123")],
                   {"t": 30, "type": "end"}))
    assert {"t": 8.2, "do": "say", "prompt": "retry_verify"} in r["actions"]


def test_int_pin_and_int_digit():
    r = run_call(L(C, H, {"t": 3, "type": "user", "text": "0 1 2 3"}), pin=123)
    assert r["verified"]
    r = run_call(L(C, H, *[{"t": 3 + i * 0.1, "type": "dtmf", "digit": int(d)} for i, d in enumerate("1234")]))
    assert r["verified"] and r["errors"] == []


def test_summary_wide_times():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 150, "type": "end"}), vm_len=100.0)
    lines = summary(r).splitlines()
    rows = lines[5:-1]
    assert lines[4] == "      t  action    detail"
    assert rows == ["  2.000  say       voicemail", "102.000  hangup"]
