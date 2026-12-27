"""Regression tests for the review findings fixed in FIX_NOTES.md."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from call_flow import run_call

def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]

C0 = {"t": 0, "type": "connect"}
H1 = {"t": 1, "type": "amd", "result": "human"}
PIN = {"t": 1.5, "type": "user", "text": "1234"}
END = {"t": 100, "type": "end"}

def acts(r):
    return [(a["t"], a["do"], a.get("prompt") or a.get("to")) for a in r["actions"]]

def u(t, text, **kw):
    return dict({"t": t, "type": "user", "text": text}, **kw)

def k(t, d):
    return {"t": t, "type": "dtmf", "digit": d}

def test_f1_status_at_transfer_start():
    r = run_call(L(C0, H1, PIN, u(2, "billing"), {"t": 4, "type": "transfer", "status": "answered"}, END))
    assert r["outcome"] == "transferred" and r["transferred_to"] == "billing" and r["ended_at"] == 4.0
    assert r["errors"] == []

def test_f2_front_desk_failure_gives_up():
    r = run_call(L(C0, H1, PIN, u(2, "agent"), {"t": 4.5, "type": "transfer", "status": "busy"}, END))
    assert [a for a in acts(r) if a[1] == "transfer"] == [(4.0, "transfer", "front_desk")]
    assert r["outcome"] == "transfer_failed" and r["ended_at"] == 6.5
    # billing still falls back to front_desk once
    r = run_call(L(C0, H1, PIN, u(2, "billing"), {"t": 5, "type": "transfer", "status": "busy"},
                   {"t": 6, "type": "transfer", "status": "busy"}, END))
    assert [a[2] for a in acts(r) if a[1] == "transfer"] == ["billing", "front_desk"]
    assert r["outcome"] == "transfer_failed"

def test_f3_silence_in_anything_else_reprompts():
    r = run_call(L(C0, H1, PIN, u(2, "hours"), END))
    assert acts(r)[:5] == [(1.0, "say", "greet_verify"), (1.5, "say", "menu"), (2.0, "say", "hours"),
                           (9.0, "say", "retry_menu"), (16.0, "say", "retry_menu")]
    assert acts(r)[5] == (23.0, "say", "transfer_notice") and r["retries"] == 2
    r = run_call(L(C0, H1, PIN, u(2, "hours"), u(10, "no thanks"), END))
    assert r["outcome"] == "completed" and r["retries"] == 1

def test_f4_hash_after_keyed_pin_ignored():
    r = run_call(L(C0, H1, k(1.5, "1"), k(1.6, "2"), k(1.7, "3"), k(1.8, "4"), k(2.0, "#"),
                   u(2.5, "billing"), END))
    assert r["retries"] == 0 and r["verified"] and acts(r)[2] == (2.5, "say", "transfer_notice")
    r = run_call(L(C0, H1, k(1.5, "5"), k(1.6, "6"), k(1.7, "7"), k(1.8, "8"), k(2.0, "#"),
                   {"t": 5, "type": "end"}))
    assert r["retries"] == 0 and acts(r)[1] == (1.8, "say", "retry_verify")

def test_f5_filler_or_low_conf_before_amd():
    r = run_call(L(C0, u(0.5, "uh", conf=0.1), {"t": 1, "type": "amd", "result": "machine"},
                   {"t": 2, "type": "beep"}, END))
    assert r["amd"] == "machine" and r["outcome"] == "voicemail_left"
    r = run_call(L(C0, u(0.5, "hello", conf=0.2), {"t": 1, "type": "amd", "result": "machine"}, END))
    assert r["amd"] == "machine"

def test_f6_spoken_pin_parsing():
    for text in ("Oh, it is one two three four", "I have 2 accounts, 1234", "one, two, three, four"):
        r = run_call(L(C0, H1, u(1.5, text), END))
        assert r["verified"], text
    r = run_call(L(C0, H1, u(1.5, "one oh three four"), END), pin="1034")
    assert r["verified"]

def test_f7_stray_transfer_moves_clock():
    r = run_call(L(C0, H1, PIN, {"t": 20, "type": "transfer", "status": "answered"}, u(10, "billing"), END))
    assert (5, "out_of_order") in r["errors"] and (4, "stray_transfer") in r["errors"]
    ts = [a["t"] for a in r["actions"]]
    assert ts == sorted(ts)

def test_f9_out_of_order_before_after_end():
    r = run_call(L(C0, H1, {"t": 5, "type": "end"}, u(2, "x"), u(6, "x")))
    assert r["errors"] == [(4, "out_of_order"), (5, "after_end")]

def test_f11_beep_before_amd():
    r = run_call(L(C0, {"t": 1, "type": "beep"}, {"t": 1.5, "type": "amd", "result": "machine"}, END))
    assert acts(r) == [(1.5, "say", "voicemail"), (13.5, "hangup", None)] and r["outcome"] == "voicemail_left"

def test_f12_negated_yes_no():
    r = run_call(L(C0, H1, PIN, u(2, "hours"), u(3, "wait I am not done"), END))
    assert acts(r)[3] == (3.0, "say", "retry_menu")
    r = run_call(L(C0, H1, PIN, u(2, "hours"), u(3, "I am not sure"), END))
    assert acts(r)[3] == (3.0, "say", "retry_menu")

def test_f13_menu_speech():
    r = run_call(L(C0, H1, PIN, u(2, "option two please"), END))
    assert acts(r)[2] == (2.0, "say", "transfer_notice") and acts(r)[3] == (4.0, "transfer", "retention")
    r = run_call(L(C0, H1, PIN, u(2, "not billing, cancel"), END))
    assert acts(r)[3] == (4.0, "transfer", "retention")
    r = run_call(L(C0, H1, PIN, u(2, "oh I don't know"), END))
    assert acts(r)[2] == (2.0, "say", "retry_menu")

def test_f18_retries_reset_on_hours_again():
    r = run_call(L(C0, H1, PIN, u(2, "hours"), u(3, "blah"), u(4, "blah"), u(5, "hours"), u(6, "blah"), END))
    assert acts(r)[6] == (6.0, "say", "retry_menu")

def test_f19_star_on_empty_buffer():
    r = run_call(L(C0, H1, k(1.5, "*"), u(2, "1234"), {"t": 5, "type": "end"}))
    assert r["retries"] == 0 and r["verified"]

def test_f20_mixed_keys_and_speech():
    r = run_call(L(C0, H1, k(1.5, "1"), k(1.6, "2"), u(2, "three four"), END))
    assert r["verified"]

def test_f21_empty_pin_never_verifies():
    r = run_call(L(C0, H1, u(1.5, "hello there"), END), pin="")
    assert not r["verified"]
