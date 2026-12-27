import json
import random

import pytest

from call_flow import run_call, summary


def L(*events):
    return [json.dumps(e) if isinstance(e, dict) else e for e in events]


def says(r):
    return [(a["t"], a["prompt"]) for a in r["actions"] if a["do"] == "say"]


def test_keys():
    r = run_call([])
    assert set(r) == {"outcome", "ended_at", "hung_up_by", "amd", "verified",
                      "transferred_to", "steps", "actions", "interrupts", "retries", "errors"}
    assert r["outcome"] == "no_answer" and r["ended_at"] is None


def test_happy_billing_transfer():
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 0.5, "type": "amd", "result": "human"},
                   {"t": 3, "type": "user", "text": "one two three four"},
                   {"t": 6, "type": "user", "text": "my bill please"},
                   {"t": 10, "type": "transfer", "status": "answered"}))
    assert r["outcome"] == "transferred"
    assert r["transferred_to"] == "billing"
    assert r["verified"]
    assert r["steps"] == ["detect", "verify", "menu", "transfer"]
    assert r["ended_at"] == 10 and r["hung_up_by"] is None
    assert r["actions"][-1] == {"t": 8.0, "do": "transfer", "to": "billing"}


def test_amd_timeout_and_barge_in():
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 4, "type": "user", "text": "1234"}))
    # amd timer at 3 -> greet at 3, plays to 5; user at 4 barges in
    assert r["amd"] == "unknown"
    assert r["interrupts"] == [{"t": 4, "prompt": "greet_verify"}]
    assert r["verified"]
    assert r["outcome"] == "incomplete"


def test_filler_during_speech_ignored():
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 0, "type": "amd", "result": "human"},
                   {"t": 1, "type": "user", "text": "Uh, okay."},
                   {"t": 1.5, "type": "user", "text": "1234", "conf": 0.3},
                   {"t": "x"}))
    assert r["interrupts"] == [] and r["retries"] == 0
    assert r["errors"] == [(5, "bad_t")]


def test_no_input_retries_and_escalate():
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 0, "type": "amd", "result": "human"},
                   {"t": 100, "type": "end"}))
    # greet 0 (ends 2), no-input 7 -> retry 7, 14 -> retry 14, 21 -> escalate
    assert says(r)[:3] == [(0, "greet_verify"), (7, "retry_verify"), (14, "retry_verify")]
    assert r["retries"] == 3
    assert ("transfer" in r["steps"])
    # transfer action at 23, timer 43 -> front_desk, no fallback -> transfer_failed
    assert r["outcome"] == "transfer_failed"
    assert r["actions"][-1] == {"t": 45.0, "do": "hangup"}


def test_fallback():
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 0, "type": "amd", "result": "human"},
                   {"t": 1, "type": "dtmf", "digit": "1"},
                   {"t": 1.1, "type": "dtmf", "digit": "2"},
                   {"t": 1.2, "type": "dtmf", "digit": "3"},
                   {"t": 1.3, "type": "dtmf", "digit": "4"},
                   {"t": 2, "type": "dtmf", "digit": "2"},
                   {"t": 3, "type": "transfer", "status": "busy"},
                   {"t": 4, "type": "transfer", "status": "busy"},
                   {"t": 5, "type": "transfer", "status": "answered"}))
    assert r["errors"] == [(8, "stray_transfer")]
    assert r["transferred_to"] == "front_desk"
    assert r["outcome"] == "transferred"
    assert len(r["interrupts"]) == 2  # dtmf '1' during greet; '2' during menu


def test_voicemail_paths():
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "beep"},
                   {"t": 3, "type": "user", "text": "x"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 14
    assert r["errors"] == [(4, "after_end")]
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 1, "type": "amd", "result": "machine"}))
    assert r["outcome"] == "incomplete"
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 100, "type": "end"}))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 18
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "beep"}),
                 leave_voicemail=False)
    assert r["outcome"] == "voicemail_skipped" and r["hung_up_by"] == "agent"
    # late beep
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 3.5, "type": "beep"}))
    assert r["outcome"] == "voicemail_left" and r["amd"] == "machine"
    assert r["interrupts"] == []


def test_menu_hours_anything_else():
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 0, "type": "user", "text": "hello"},
                   {"t": 2, "type": "user", "text": "1 2 3 4"},
                   {"t": 4, "type": "user", "text": "what are your hours"},
                   {"t": 6, "type": "user", "text": "yes"},
                   {"t": 8, "type": "dtmf", "digit": "3"},
                   {"t": 10, "type": "user", "text": "bills"},
                   {"t": 12, "type": "user", "text": "that's all"}))
    assert r["steps"] == ["detect", "verify", "menu", "anything_else", "menu",
                          "anything_else"]
    assert r["outcome"] == "completed" and r["ended_at"] == 14
    assert r["retries"] == 1


def test_wrong_pins():
    r = run_call(L({"t": 0, "type": "connect"},
                   {"t": 0, "type": "amd", "result": "human"},
                   {"t": 2, "type": "dtmf", "digit": "#"},
                   {"t": 4, "type": "user", "text": "1111"},
                   {"t": 6, "type": "dtmf", "digit": "5"},
                   {"t": 20, "type": "end"}))
    # third wrong attempt: no-input timer at 11 with buffer '5'
    assert r["outcome"] == "verify_failed" and r["ended_at"] == 13
    assert r["retries"] == 0


def test_validation_codes():
    r = run_call(["", "  # c", "{", "[]", '{"t": true, "type": "connect"}',
                  '{"t": -1, "type": "connect"}', '{"t": 1e400, "type": "connect"}',
                  '{"t": ' + "9" * 400 + ', "type": "connect"}',
                  '{"t": 1, "type": "nope"}', '{"t": 1, "type": "user", "text": 3}',
                  '{"t": 1, "type": "user", "text": "a", "conf": 2}',
                  '{"t": 1, "type": "dtmf", "digit": "12"}',
                  '{"t": 5, "type": "beep"}', '{"t": 4, "type": "connect"}',
                  '{"t": 5, "type": "hangup"}', "garbage"])
    codes = [c for _, c in r["errors"]]
    assert codes == ["bad_json", "bad_json", "bad_t", "bad_t", "bad_t", "bad_t", "bad_type",
                     "bad_field", "bad_field", "bad_field", "before_connect",
                     "out_of_order", "after_end"]
    assert r["outcome"] == "no_answer" and r["hung_up_by"] == "caller"


def test_summary():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "beep"}, "x"))
    s = summary(r)
    assert s.split("\n")[:5] == [
        "CALL SUMMARY", "outcome: voicemail_left",
        "amd: machine  verified: no  retries: 0  interrupts: 0  errors: 1",
        "ended: 13.000  by: agent", "     t  action    detail"]
    assert " 1.000  say       voicemail" in s
    assert "13.000  hangup" in s.split("\n")
    assert s.endswith("errors:\n  line 3: after_end")


def test_fuzz_never_raises():
    rng = random.Random(1)
    types = ["connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end", "x"]
    for _ in range(2000):
        lines = []
        t = 0
        for _ in range(rng.randint(0, 25)):
            t += rng.choice([0, 0.5, 1, 3, 7, -1])
            e = {"t": t, "type": rng.choice(types)}
            e["result"] = rng.choice(["human", "machine", "unknown", 1])
            e["text"] = rng.choice(["1234", "agent", "uh", "hours", "yes", "no", 5])
            if rng.random() < 0.5:
                e["conf"] = rng.choice([0.1, 0.9, 1, True])
            e["digit"] = rng.choice(list("0123456789*#") + ["", [1]])
            e["status"] = rng.choice(["answered", "busy", "no_answer", "failed", None])
            lines.append(json.dumps(e) if rng.random() < 0.9 else rng.choice(["{", "", "#"]))
        r = run_call(lines)
        summary(r)
