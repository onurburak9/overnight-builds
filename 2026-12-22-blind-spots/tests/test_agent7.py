import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent.parent))
from blindspots.agent7 import spelled_name
from blindspots.calls import WANT, but
from blindspots.run import run_call
from compare import careful_name, sets

@pytest.mark.parametrize("said, now, want", [("The name is Karen Clark, C-L-A-R-K-E.", "", "Karen Clarke"), ("No, the name is Omar Had at H-A-D-D-A-D.", "", "Omar Haddad"),
    ("No, the name is Martha Red R E E D.", "Marta Red", "Martha Reed"), ("It's P-A-L-M-E-R.", "Judy Plummer", "Judy Palmer"), ("Judy Palmer.", "", None), ("Yes, that's right.", "Jo Lee", None)])
def test_spelled_name(said, now, want):
    assert spelled_name(said, now) == want

@pytest.mark.parametrize("name", sorted(sets()["seventh"]))
def test_v7_typed(name):
    c = careful_name(sets()["seventh"][name])
    want = [c["want"]] if c["want"] else []
    ok = run_call(c, version=7)["records"] == want
    assert ok != (name in {"pauses_in_email", "old_work_email"})  # both end with the text link instead

def test_a_misheard_name_is_spelled_right():
    c = dict(rules=but({"hear": r"last name", "say": "Karen Clark"}), want={**WANT, "name": "Karen Clarke"}, days=["Tuesday"])
    assert run_call(c, version=7)["records"][0]["name"] == "Karen Clark"
    assert run_call(careful_name(c), version=7)["records"] == [c["want"]]

def test_nobody_was_born_in_the_1800s():
    c = dict(rules=but({"hear": r"date of birth", "say": "april fourth, eighteen sixty nine."}), want={**WANT, "dob": "1969-04-04"}, days=["Tuesday"])
    assert run_call(c, version=7)["records"] == [c["want"]]
