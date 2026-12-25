import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent.parent))
from blindspots.agent5 import LINK, OFFER, join_dots
from blindspots.agent6 import like_name
from blindspots.calls import WANT, but
from blindspots.run import run_call

@pytest.mark.parametrize("said, want", [("Anna. Parker at example.com", "Anna.Parker at example.com"), ("No. bob at example.com", "No. bob at example.com"),
    ("Yes. Bob at example dot com", "Yes. Bob at example dot com"), ("Anna.parker at example.com", "Anna.parker at example.com"), ("Okay. Thanks.", "Okay. Thanks.")])
def test_join_dots(said, want):
    assert join_dots(said) == want

@pytest.mark.parametrize("email, name, want", [("anna.perker@example.com", "Anna Parker", "anna.parker@example.com"), ("leo777@example.com", "Leo Marchetti", "leo777@example.com"),
    ("omar.hadad@gummil.com", "Omar Haddad", "omar.haddad@gmail.com"), ("sunflower@aol.com", "Ann Low", "sunflower@aol.com"), ("a.parker@example.com", "Anna Parker", "a.parker@example.com")])
def test_like_name(email, name, want):
    assert like_name(email, name) == want

def call(*first):
    return dict(rules=but(*first), want={**WANT, "email": LINK}, days=["Tuesday"])

@pytest.mark.parametrize("version", [5, 6])
@pytest.mark.parametrize("first", [
    [{"hear": r"what is your email", "say": "Jolie eggs ample"}],
    [{"hear": r"[Yy]our email is", "say": "No, the email is zed dot lee at example dot com.", "once": True}, {"hear": r"[Yy]our email is", "say": "No, the email is zoe dot lee at example dot com.", "once": True}]])
def test_two_misses_and_it_offers_a_link(version, first):
    r = run_call(call(*first), version=version)
    assert r["records"] == [call()["want"]]
    said = " ".join(h["text"] for h in r["history"] if h["type"] == "assistant")
    assert OFFER.strip() in said and LINK not in said

def test_one_miss_is_forgiven():
    r = run_call(dict(rules=but({"hear": r"what is your email", "say": "Jolie eggs ample", "once": True}), want=WANT, days=["Tuesday"]), version=5)
    assert r["records"] == [WANT]
