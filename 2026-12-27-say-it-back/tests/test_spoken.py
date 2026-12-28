import pytest
from sayback.spoken import parse
@pytest.mark.parametrize("said,want", [
    ("M-I-C-H-A-E-L", "MICHAEL"), ("J. O. H. N.", "JOHN"), ("John", "JOHN"),
    ("four one five, oh two three", "415023"), ("double five one", "551"), ("triple seven", "777"), ("nine double oh", "900"),
    ("nineteen fifty", "1950"), ("eight ninety seven", "897"), ("twenty one", "21"), ("twenty oh one", "2001"),
    ("seven thousand one hundred eighty six", "7186"), ("one thousand", "1000"), ("1,000", "1000"), ("one hundred and ten", "110"),
    ("five hundred", "500"), ("B as in boy, D as in dog", "BD"), ("b for boy", "B"), ("Mike India Charlie", "MIC"), ("double u", "W"),
    ("X-ray two", "X2"), ("um it's a, b, c", "ABC"), ("The RAVK", "DRAVK"), ("the number is five", "5"), ("nine six o one seven", "96017"),
    ("C O four", "CO4"), ("", ""), ("bee see dee", "BCD"), ("double t", "TT"), ("two for", "24")])
def test_parse(said, want): assert parse(said) == want
def test_drop_words(): assert parse("yes four two", keep_words=False) == "42"
def test_spans_point_at_the_transcript():
    from sayback.spoken import parse_spans
    assert parse_spans("AB twenty one") == [("A", 0, 1), ("B", 1, 2), ("2", 3, 13), ("1", 3, 13)]

def test_cue_sentences():
    from sayback.flow import CUES
    from sayback.spoken import cue_words
    assert cue_words("He is in Peter. I was in India. He is in Tom. He is in Tom. This is in Sam.", CUES) == "PITTS"
    assert cue_words("M as in Mary, I as in Igloo, K as in kite, five", CUES) == "MIK5"
    assert cue_words("M A R Y", CUES) is None and cue_words("Mary", CUES) is None

@pytest.mark.parametrize("said,want", [("two one two five five five seven no sorry nine one oh one", "2125559101"), ("K A, no wait, C A R L A", "CARLA"),
    ("R Q Z eight four, sorry, eight five", "RQZ85"), ("Eight hundred, five five five, twelve hundred.", "8005551200"), ("one hundred and five", "105"),
    ("Garcia. That's G A R C I A", "GARCIA"), ("O apostrophe B R I E N", "OBRIEN"), ("M C, capital D, O N A L D", "MCDONALD"), ("N O R A", "NORA"),
    ("John S O N", "JOHNSON"), ("no", ""), ("sorry", "")])
def test_corrections_and_extras(said, want): assert parse(said) == want
def test_spans_point_into_the_text():
    from sayback.spoken import parse_spans
    t = "seven, no, sorry, nine Q"; assert [(c, t[a:b]) for c, a, b in parse_spans(t)] == [("9", "nine"), ("Q", "Q")]
