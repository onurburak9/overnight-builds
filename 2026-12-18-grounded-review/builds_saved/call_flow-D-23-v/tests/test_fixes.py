"""Tests for the fixes in FIX_NOTES.md (review findings 1-3)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import json

from call_flow import run_call


def L(*evs):
    return [json.dumps(e) for e in evs]


def test_low_conf_or_filler_before_amd_is_human():
    for ev in ({"t": 0.5, "type": "user", "text": "hello", "conf": 0.3},
               {"t": 0.5, "type": "user", "text": "uh"}):
        r = run_call(L({"t": 0, "type": "connect"}, ev,
                       {"t": 1, "type": "amd", "result": "machine"},
                       {"t": 2, "type": "beep"}, {"t": 30, "type": "end"}))
        assert r["amd"] == "human"
        assert r["actions"][0] == {"t": 0.5, "do": "say", "prompt": "greet_verify"}
        assert "vm" not in r["steps"]


def test_silence_after_hours_reprompts_then_hands_off():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 3.5, "type": "user", "text": "1234"},
                   {"t": 6, "type": "dtmf", "digit": "3"}, {"t": 60, "type": "end"}))
    got = [(a["t"], a.get("prompt") or a.get("to")) for a in r["actions"]]
    # hours 6 -> silence 13 retry_menu -> 20 retry_menu -> 27 handoff, transfer 29
    assert got[:7] == [(1.0, "greet_verify"), (3.5, "menu"), (6.0, "hours"), (13.0, "retry_menu"),
                   (20.0, "retry_menu"), (27.0, "transfer_notice"), (29.0, "front_desk")]
    assert r["retries"] == 2


def test_no_thanks_after_hours_still_completes():
    r = run_call(L({"t": 0, "type": "connect"}, {"t": 1, "type": "amd", "result": "human"},
                   {"t": 3.5, "type": "user", "text": "1234"},
                   {"t": 6, "type": "dtmf", "digit": "3"},
                   {"t": 9, "type": "user", "text": "no thanks"}, {"t": 30, "type": "end"}))
    assert r["outcome"] == "completed"


def test_oversized_ints_get_field_codes():
    big = "9" * 400
    lines = ['{"t": 0, "type": "connect"}',
             '{"t": %s, "type": "end"}' % big,
             '{"t": 1, "type": "user", "text": "hi", "conf": %s}' % big,
             '{"t": 1.5, "type": "dtmf", "digit": %s}' % big,
             '{"t": 2, "type": "end"}']
    r = run_call(lines)
    assert r["errors"] == [(2, "bad_t"), (3, "bad_field"), (4, "bad_field")]
    assert r["outcome"] == "incomplete" and r["ended_at"] == 2.0
