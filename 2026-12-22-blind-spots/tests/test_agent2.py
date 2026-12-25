import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent.parent))
from blindspots.agent2 import hear_birth, hear_day, hear_email, hear_name, hear_time
from blindspots.calls import CALLS
from blindspots.more_calls import CALLS as MORE
from blindspots.checks import LAYERS
from blindspots.run import run_call

TUE, FRI, WED = ["09:30", "14:00"], ["13:00", "16:15"], ["10:15"]

@pytest.mark.parametrize("said, slots, want", [
    ("The later one, please.", FRI, "16:15"), ("The first one.", FRI, "13:00"), ("One o'clock.", FRI, "13:00"),
    ("Nine thirty is too early, so two.", TUE, "14:00"), ("Not nine thirty. Two.", TUE, "14:00"),
    ("Nine thirty or two?", TUE, None), ("9:30 a.m. please", TUE, "09:30"), ("2 PM", TUE, "14:00"), ("2:00", TUE, "14:00"),
    ("Four works.", FRI, "16:15"), ("Quarter past four", FRI, "16:15"), ("Half past nine.", TUE, "09:30"),
    ("That one works.", WED, "10:15"), ("Three.", TUE, None), ("The afternoon one", TUE, "14:00"), ("Neither works", TUE, None),
    ("two, no, nine thirty", TUE, "09:30"), ("I can't do nine thirty, do you have the other one?", TUE, "14:00")])
def test_time(said, slots, want):
    assert hear_time(said, slots) == want

def test_agreeing_to_a_day_is_not_picking_its_only_time():
    assert hear_time("Okay, Wednesday then.", WED, agrees=False) is None

@pytest.mark.parametrize("said, want", [
    ("Thursday, I can't do Tuesday.", "Thursday"), ("Tuesday, no, sorry, Thursday.", "Thursday"), ("Not Tuesday or Friday.", None),
    ("Not Tuesday, Friday.", "Friday"), ("Tuesday doesn't work, but Friday does.", "Friday"), ("Fridays are best", "Friday")])
def test_day(said, want):
    assert hear_day(said) == want

@pytest.mark.parametrize("said, want", [
    ("Ian McDonald.", "Ian McDonald"), ("It's Priya Raman.", "Priya Raman"), ("My name is Fiona Clarke.", "Fiona Clarke"),
    ("Mary-Kate O'Brien", "Mary-Kate O'Brien"), ("Ludwig van der Berg.", "Ludwig van der Berg"), ("José Núñez", "José Núñez"),
    ("jo lee", "Jo Lee"), ("Yes, it's Jo Lee.", "Jo Lee"), ("Jo.", None), ("I don't know", None), ("What was that?", None),
    ("Mary Ann Smith", "Mary Ann Smith")])
def test_name(said, want):
    assert hear_name(said) == want

@pytest.mark.parametrize("said, want", [
    ("The 4th of September, 1976.", "1976-09-04"), ("September 4th, 76", "1976-09-04"), ("3/5/1990", "1990-03-05"),
    ("February 30th, 1990", None), ("March 5th, 2050", None), ("November 30th, 08.", "2008-11-30"), ("Sept 4, 1976", "1976-09-04"),
    ("March 5th, sorry, March 6th, 1990", "1990-03-06"), ("March 5th", None)])
def test_birth(said, want):
    assert hear_birth(said) == want

@pytest.mark.parametrize("said, want", [
    ("fiona dash clarke at talk dash home dot co dot uk", "fiona-clarke@talk-home.co.uk"),
    ("rosa dot m dot delgado at hotmail dot com", "rosa.m.delgado@hotmail.com"), ("it's j o n dot p at gmail dot com.", "jon.p@gmail.com"),
    ("j, o, n at gmail dot com", "jon@gmail.com"), ("jo.lee@example.com", "jo.lee@example.com"), ("I don't have one", None),
    ("john at gmail dot com, sorry, jon at gmail dot com", "jon@gmail.com")])
def test_email(said, want):
    assert hear_email(said) == want

@pytest.mark.parametrize("name", [*CALLS, *MORE])
def test_v2_makes_the_right_record_on_every_known_caller(name):
    c = {**CALLS, **MORE}[name]
    r = run_call(c, version=2)
    assert r["records"] == ([c["want"]] if c["want"] else [])
    assert not LAYERS["clock"](r, c)

def silent(version):
    r = run_call({"rules": [], "caller": {"hello_after": 999}}, version=version)
    return " ".join(e["word"] for e in r["events"] if e["kind"] == "agent_word").count("still there?"), r["timed_out"]

def test_a_caller_who_never_speaks():
    assert silent(1) == (1, True)   # version 1 asks once and then holds the line for ever
    assert silent(2) == (2, False)  # version 2 asks twice, then says goodbye and hangs up
