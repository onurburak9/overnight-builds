from courtside.score_text import load_roster
from courtside.snap import Snapper, asr_fix, key

S = Snapper(load_roster())


def test_asr_fix_quirks():
    assert asr_fix("Sam Mrs. the layup") == "sam misses the layup"
    assert asr_fix("Turn over Anna") == "turnover anna"
    assert asr_fix("Kai Kai Kai steal") == "kai steal"


def test_snap_word_split():
    e = S.parse("Boredev")
    assert (e.kind, e.player) == ("reb", "Dev") and e.confidence <= 0.7


def test_rules_first():
    e = S.parse("Mike three good")
    assert (e.kind, e.player, e.points, e.made) == ("shot", "Mike", 3, True) and e.confidence == 1.0


def test_chatter_not_snapped():
    assert S.parse("What's the score?").kind == "none"
    assert S.parse("hands up").kind == "none"


def test_key_keeps_first_vowel():
    assert key("Kai") != key("Hi") and key("Dev") != key("Dove")
