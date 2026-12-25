import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent.parent))
from blindspots.calls import CALLS, WANT, but
from blindspots.run import run_call
from compare import sets
from late import one

@pytest.mark.parametrize("find, speak", [(2.5, 0.5), (4.0, 1.5), (6.0, 3.5), (8.0, 2.5), (8.0, 5.5)])
def test_speaking_during_a_slow_look_up(find, speak):
    assert not one((7, find, speak, "Hello, are you there?"))["ok"]
    r = one((8, find, speak, "Hello, are you there?"))
    assert r["ok"] and not r["empty"]

def test_times_are_offered_once_when_nobody_speaks():
    for secs in (0.4, 3.0, 7.0):
        r = run_call(dict(CALLS["plain"], backend={"find_s": secs}), version=8)
        said = " ".join(h["text"] for h in r["history"] if h["type"] == "assistant")
        assert said.count("On Tuesday I have") == 1 and r["records"] == [WANT]

def test_no_openings_is_said_when_the_caller_spoke():
    c = dict(rules=[{"hear": r"check that day", "say": "Okay.", "during": True, "delay": 1.5, "once": True}, {"hear": "no openings", "say": "Then Tuesday."},
                    *but({"hear": r"weekday would", "say": "Monday please.", "once": True})], want=WANT, days=["Monday", "Tuesday"], backend={"find_s": 4.0})
    assert run_call(c, version=8)["records"] == [WANT]

def test_email_in_two_breaths():
    c = dict(rules=but({"hear": r"what is your email", "parts": [("It's jo dot lee,", 1.4), ("at example dot com.", 0)], "once": True}), want=WANT, days=["Tuesday"])
    assert run_call(c, version=8)["records"] == [WANT]

@pytest.mark.parametrize("name", sorted(sets()["ninth"]))
def test_v8_ninth(name):
    c = sets()["ninth"][name]
    assert run_call(c, version=8)["records"] == ([c["want"]] if c["want"] else [])

def test_a_failed_look_up_isnt_called_a_full_day():
    c = dict(rules=[{"hear": r"check that day", "say": "Okay.", "during": True, "delay": 1.5, "once": True}, {"hear": "didn't answer", "say": "Tuesday."}, *CALLS["plain"]["rules"]],
             want=WANT, days=["Tuesday", "Tuesday"], backend={"find_s": 4.0, "fail_first": "find_slots"})
    r = run_call(c, version=8)
    assert r["records"] == [WANT] and "no openings" not in " ".join(h["text"] for h in r["history"] if h["type"] == "assistant")
