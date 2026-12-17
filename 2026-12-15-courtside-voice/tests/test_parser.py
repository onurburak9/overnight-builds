import pytest
from courtside.names import Roster, phonetic
from courtside.parser import Parser
from courtside.game import Game

ROSTER = Roster.from_dict({"Blue": [{"name": "Mike", "number": 7}, "Sam", "Ana", "Jon", "Lee"],
                           "Gray": [{"name": "Dev", "number": 3}, "Rosa", "Kai", "Nate", "Nat"]})
P = Parser(ROSTER)


@pytest.mark.parametrize("text,key", [
    ("Mike three, good", ("shot", "Mike", 3, True, None, None)),
    ("Mike for two", ("shot", "Mike", 2, True, None, None)),
    ("Sam layup", ("shot", "Sam", 2, True, None, None)),
    ("Mike three no good", ("shot", "Mike", 3, False, None, None)),
    ("Jon bricks from three", ("shot", "Jon", 3, False, None, None)),
    ("Ana free throw good", ("shot", "Ana", 1, True, None, None)),
    ("Ana free throw miss", ("shot", "Ana", 1, False, None, None)),
    ("Mike three, Ana with the assist", ("shot", "Mike", 3, True, "Ana", None)),
    ("board Sam", ("reb", "Sam", None, None, None, None)),
    ("Sam rebound", ("reb", "Sam", None, None, None, None)),
    ("steal Jon", ("stl", "Jon", None, None, None, None)),
    ("Jon blocks it", ("blk", "Jon", None, None, None, None)),
    ("turnover Mike", ("tov", "Mike", None, None, None, None)),
    ("foul on Sam", ("foul", "Sam", None, None, None, None)),
    ("Lee in for Mike", ("sub", "Lee", None, None, None, "Mike")),
    ("assist Ana", ("ast", "Ana", None, None, None, None)),
    ("number 7 three good", ("shot", "Mike", 3, True, None, None)),
    ("scratch that", ("undo", None, None, None, None, None)),
    ("no, that was Sam", ("fix_player", "Sam", None, None, None, None)),
    ("make that a three", ("fix_points", None, 3, None, None, None)),
    ("box out!", ("none", None, None, None, None, None)),
    ("let's go Blue", ("none", None, None, None, None, None)),
    ("what's the score?", ("none", None, None, None, None, None)),
])
def test_calls(text, key):
    assert P.parse(text).key() == key


def test_fuzzy_name():
    e = P.parse("John three good")
    assert e.player == "Jon" and e.confidence < 1.0


def test_close_names_flagged():
    e = P.parse("Nath two")
    assert e.confidence <= 0.5


def test_phonetic():
    assert phonetic("Jon") == phonetic("John")
    assert phonetic("Anna") == phonetic("Ana")


def test_game_box_and_undo():
    g = Game(ROSTER)
    for c in ["Mike three good, Ana with the assist", "board Sam", "Sam layup", "scratch that", "Sam two",
              "Dev three no good", "Kai rebound", "Rosa free throw good", "no, that was Nate", "Mike two", "make that a three"]:
        g.apply(P.parse(c))
    b = g.box()
    assert b["Mike"]["PTS"] == 6 and b["Mike"]["3PM"] == 2
    assert b["Ana"]["AST"] == 1 and b["Sam"]["PTS"] == 2 and b["Sam"]["REB"] == 1
    assert b["Nate"]["FTM"] == 1 and b["Rosa"]["FTA"] == 0
    assert g.score() == {"Blue": 8, "Gray": 1}
