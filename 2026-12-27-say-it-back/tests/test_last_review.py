"""Wrong values found by the last outside review (5:35 AM), before anyone read them back. Each of these was saved as "agreed" or "matched"."""
import asyncio, pytest
from sayback.flow import Capture
from evals.name_list import load
from tests.test_livekit import call
from tests.test_livekit_second import Whole
N = load(); D = dict(kind="digits", length=10)

def go(a, b, *ans, **kw):
    c = Capture(**{"policy": "second+ask", **kw}); c.start(); s = c.on_answer(a, second=b)
    for x in ans: s = c.on_answer(x)
    return s

@pytest.mark.parametrize("a,b", [
    ("555-0134, area code 415", "five five five oh one three four area code four one five"),
    ("555-0134, 415 area code", "555 0134 415 area code"),
    ("415-555-0523. Sorry, area code 510.", "four one five five five five oh five two three sorry area code five one oh"),
    ("415 555 0134, I mean 0135", "4155550134 I mean 0135")])
def test_number_put_right_halfway_is_read_back(a, b): assert not go(a, b, **D).done

@pytest.mark.parametrize("a", ["4155550134", "Area code 415, 555-0134", "1-415-555-0134", "plus one, four one five, five five five, oh one three four"])
def test_plain_number_still_needs_none(a): s = go(a, "415 555 0134", **D); assert (s.value, s.status) == ("4155550134", "agreed")

@pytest.mark.parametrize("w", ["It's Reed.", "Stevens.", "Hey.", "Pardon?", "Okay.", "Mary."])
def test_name_said_but_not_spelled_is_never_agreed(w): assert not go(w, w, kind="name", known=N).done
def test_spelled_name_still_agrees(): s = go("R E E D", "R-E-E-D", kind="name", known=N); assert (s.value, s.status) == ("REED", "agreed")

@pytest.mark.parametrize("a", ["no", "What?", "um, sorry?"])
def test_unclear_answer_never_picks_a_record(a):
    s = go("S A K E R", None, a, kind="name", policy="lookup", directory={"BAKER", "FAKER"}); assert not s.done or s.status == "unresolved"
def test_clear_answer_still_picks_one(): s = go("S A K E R", None, "F as in Florida", kind="name", policy="lookup", directory={"baker", "faker"}); assert (s.value, s.status) == ("FAKER", "matched")

def test_single_not_double(): assert go("M I L E R", "M I L L E R", "single, not double", "yes", kind="name", known=N).value == "MILER"
def test_double_not_single(): assert go("M I L E R", "M I L L E R", "double, not single", "yes", kind="name", known=N).value == "MILLER"
def test_five_not_nine(): assert go("415-555-0134", "415-955-0134", "five, not nine", "yes", **D).value == "4155550134"
def test_a_plain_list_of_names_will_do(): assert go("S M I T H", "S M I T H", kind="name", known=["Smith", "Jones"]).status == "agreed"

def test_call_me_at_waits_for_the_rest():
    r = str(call([["call me at four one five", "five five five oh one three four"], "yes"], kind="digits", policy="readback", length=10)); assert "4155550134" in r and "confirmed" in r, r
def test_call_me_at_still_uses_the_second_one():
    t = "call me at 415-555-0134"; r = str(call([[0.4, t], "yes"], second=Whole(t), kind="digits", policy="second+ask", length=10)); assert "agreed" in r and "heard" in r, r
def test_keypad_is_refused_up_front():
    from sayback.livekit_task import SayItBackTask
    async def make(): SayItBackTask(kind="digits", policy="keypad")
    with pytest.raises(ValueError, match="key presses"): asyncio.run(make())
