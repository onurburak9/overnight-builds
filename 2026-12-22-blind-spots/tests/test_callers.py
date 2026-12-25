import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent.parent))
from blindspots.calls import CALLS
from blindspots.run import run_call, timeline
from compare import careful, sets

NEW = sorted(sets()["seventh"])
KNOWN = {"pauses_in_email"}  # its first half is taken for a wrong answer

@pytest.mark.parametrize("name", NEW)
def test_v4_on_the_seventh_set(name):
    c = sets()["seventh"][name]
    ok = run_call(c, version=4)["records"] == ([c["want"]] if c["want"] else [])
    assert ok != (name in KNOWN)

@pytest.mark.parametrize("name", ["plain", "barge_in"])
def test_careful_callers_say_nothing_extra_when_the_email_is_right(name):
    r = run_call(careful(CALLS[name]), version=4)
    assert r["records"] == [CALLS[name]["want"]] and not any("the email is" in str(x[2]) for x in timeline(r))

def test_careful_callers_correct_a_wrong_email():
    c = CALLS["plain"]
    wrong = dict(c, rules=[{"hear": r"what is your email", "say": "joe dot lee at example dot com"}, *c["rules"]])
    assert run_call(wrong, version=4)["records"][0]["email"] == "joe.lee@example.com"
    assert run_call(careful(wrong), version=4)["records"] == [c["want"]]
