"""Regression tests for the review findings (see FIX_NOTES.md)."""
import json
import random
from call_flow import run_call, summary

C = {"t": 0, "type": "connect"}
H = {"t": 0.5, "type": "amd", "result": "human"}


def L(*evs):
    return [e if isinstance(e, str) else json.dumps(e) for e in evs]


def U(t, text, conf=None):
    e = {"t": t, "type": "user", "text": text}
    if conf is not None:
        e["conf"] = conf
    return e


def D(t, d):
    return {"t": t, "type": "dtmf", "digit": d}


def E(t):
    return {"t": t, "type": "end"}


def X(t, status):
    return {"t": t, "type": "transfer", "status": status}


def prompts(r):
    return [a.get("prompt") or a.get("to") or a["do"] for a in r["actions"]]


def times_sorted(r):
    ts = [a["t"] for a in r["actions"]]
    return ts == sorted(ts)


# 1
def test_huge_ints_do_not_crash():
    r = run_call(L(C, '{"t":1' + "0" * 400 + ',"type":"end"}'))
    assert r["errors"] == [(2, "bad_t")]
    r = run_call(L(C, '{"t":1,"type":"user","text":"hi","conf":1' + "0" * 400 + "}"))
    assert r["errors"] == [(2, "bad_field")]


# 2
def test_stray_transfer_has_no_effect():
    r = run_call(L(C, H, X(20, "answered"), U(8, "1234"), E(30)))
    assert r["errors"] == [(3, "stray_transfer")]
    assert times_sorted(r)
    assert prompts(r)[:3] == ["greet_verify", "retry_verify", "menu"]


# 3
def test_status_at_transfer_start():
    r = run_call(L(C, H, U(3, "1234"), D(6, "1"), X(8, "answered"), E(40)))
    assert r["errors"] == []
    assert r["outcome"] == "transferred" and r["transferred_to"] == "billing"


# 4
def hours_flow(*tail):
    return L(C, H, U(3, "1234"), D(6, "3"), U(9, "no thanks"), *tail)


def test_caller_hangs_up_during_goodbye():
    r = run_call(hours_flow({"t": 9.5, "type": "hangup"}, E(20)))
    assert r["outcome"] == "completed"
    assert r["ended_at"] == 9.5 and r["hung_up_by"] == "caller"
    assert r["actions"][-1]["do"] == "say"


def test_log_ends_during_goodbye():
    r = run_call(hours_flow(E(9.5)))
    assert r["outcome"] == "completed" and r["ended_at"] == 9.5 and r["hung_up_by"] is None
    r = run_call(hours_flow(E(11)))
    assert r["ended_at"] == 11.0 and r["hung_up_by"] == "agent"


def test_machine_hangs_up_during_voicemail():
    r = run_call(L(C, {"t": 1, "type": "amd", "result": "machine"}, {"t": 2, "type": "beep"},
                   {"t": 5, "type": "hangup"}, E(30)))
    assert r["outcome"] == "voicemail_left" and r["ended_at"] == 5 and r["hung_up_by"] == "caller"


# 5
def test_verify_reprompts_capped():
    r = run_call(L(C, H, U(3, "1111"), U(6, "2222"), E(200)))
    assert r["retries"] == 2
    assert prompts(r)[:4] == ["greet_verify", "retry_verify", "retry_verify", "transfer_notice"]


def test_three_wrong_pins_still_fail():
    r = run_call(L(C, H, U(3, "1"), U(6, "2"), U(9, "3"), E(30)))
    assert r["outcome"] == "verify_failed" and r["retries"] == 2


# 6
def test_silence_after_hours_reprompts():
    r = run_call(L(C, H, U(3, "1234"), D(6, "3"), U(14, "no"), E(30)))
    assert prompts(r)[:5] == ["greet_verify", "menu", "hours", "retry_menu", "goodbye"]
    assert r["steps"] == ["detect", "verify", "menu", "anything_else"]
    assert r["retries"] == 1 and r["outcome"] == "completed"


# 8
def test_early_beep():
    r = run_call(L(C, {"t": 1, "type": "beep"}, {"t": 1.5, "type": "amd", "result": "machine"}, E(30)))
    assert r["actions"][0] == {"t": 1.5, "do": "say", "prompt": "voicemail"}


# 9
def test_backchannels_do_not_barge_in():
    r = run_call(L(C, H, U(1, "yeah"), U(1.5, "uh huh"), E(3)))
    assert r["interrupts"] == [] and r["retries"] == 0


# 10
def test_oh_filler_and_zero():
    r = run_call(L(C, H, U(3, "Oh, it's 1234"), E(4)))
    assert r["verified"]
    r = run_call(L(C, H, U(3, "one oh two three"), E(4)), pin="1023")
    assert r["verified"]
    r = run_call(L(C, H, U(3, "one two three oh"), E(4)), pin="1230")
    assert r["verified"]


# 11
def test_noise_during_detection_is_not_human():
    r = run_call(L(C, U(0.2, "", 0.05), {"t": 0.6, "type": "amd", "result": "machine"}, E(30)))
    assert r["amd"] == "machine"


# 12
def menu_choice(text):
    r = run_call(L(C, H, U(3, "1234"), U(6, text), X(10, "answered"), E(40)))
    return r


def test_menu_negation_and_cues():
    assert menu_choice("I don't want to cancel, just billing")["transferred_to"] == "billing"
    assert menu_choice("option one please")["transferred_to"] == "billing"
    assert prompts(menu_choice("I want to open an account"))[2] == "retry_menu"
    assert prompts(menu_choice("when are you open"))[2] == "hours"


def test_anything_else_mixed_answers():
    base = [C, H, U(3, "1234"), D(6, "3")]
    r = run_call(L(*base, U(9, "no, I need more help"), E(10)))
    assert prompts(r)[-1] == "retry_menu"
    r = run_call(L(*base, U(9, "nothing else"), E(20)))
    assert r["outcome"] == "completed"


# 13
def test_lenient_fields():
    r = run_call(L(C, H, {"t": 3, "type": "user", "text": "1234", "conf": None}, E(4)))
    assert r["verified"] and r["errors"] == []
    r = run_call(L(C, H, *[{"t": 3 + i * 0.1, "type": "dtmf", "digit": int(d)} for i, d in enumerate("1234")], E(4)))
    assert r["verified"] and r["errors"] == []
    r = run_call(["\ufeff" + json.dumps(C)] + L(H, U(3, "1234"), E(4)))
    assert r["verified"] and r["errors"] == []


# 16
def test_summary_wide_times_and_float_times():
    r = run_call(L(C, H, E(300)), transfer_timeout=100)
    assert all(isinstance(a["t"], float) for a in r["actions"])
    lines = summary(r).splitlines()
    table = lines[4:]
    assert table[0] == "      t  action    detail"
    assert {row.index(".") for row in table[1:]} == {3}       # decimal points line up
    assert any(row.startswith("123.500") for row in table[1:])
    # times under 100 s keep the brief's 6-wide column
    assert summary(run_call(L(C, H, E(5)))).splitlines()[4] == "     t  action    detail"


# 17
def test_whole_string_log():
    r = run_call("\n".join(L(C, H, U(3, "1234"), E(4))))
    assert r["verified"] and r["errors"] == []


def test_fuzz_never_crashes():
    rnd = random.Random(7)
    types = ["connect", "amd", "beep", "user", "dtmf", "transfer", "hangup", "end", "zz"]
    for _ in range(2000):
        evs = []
        t = 0.0
        for _ in range(rnd.randint(0, 14)):
            t += rnd.choice([0, 0.1, 0.5, 1, 2, 5, 25, -1])
            typ = rnd.choice(types)
            e = {"t": round(t, 2), "type": typ}
            if typ == "amd":
                e["result"] = rnd.choice(["human", "machine", "unknown", "x"])
            if typ == "user":
                e["text"] = rnd.choice(["1234", "billing", "no", "yes", "uh", "", "cancel", "0", "agent"])
                if rnd.random() < 0.3:
                    e["conf"] = rnd.choice([0.1, 0.9, None, 2])
            if typ == "dtmf":
                e["digit"] = rnd.choice(list("01234#*") + [5, "x"])
            if typ == "transfer":
                e["status"] = rnd.choice(["answered", "busy", "no_answer", "failed"])
            evs.append(e if rnd.random() > 0.05 else "{bad")
        r = run_call(L(*evs))
        assert times_sorted(r)
        summary(r)
