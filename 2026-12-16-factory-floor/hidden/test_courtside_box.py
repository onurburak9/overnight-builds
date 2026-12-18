"""Hidden acceptance suite for T1. Test names start with the spec clause id they check."""
import pytest
from courtside_box import BoxScore

ROSTER = {"Home": ["Kai", "Maya", "Jo", "Jordan", "Ana", "Bea", "Cy"], "Away": ["Sam", "Lee", "Max"]}


@pytest.fixture
def b():
    return BoxScore({k: list(v) for k, v in ROSTER.items()})


def test_C1_two_word_and_digit(b):
    assert b.call("Kai two") == {"ok": True, "player": "Kai", "event": "2pm"}
    assert b.call("kai 2")["event"] == "2pm"
    s = b.player("Kai")
    assert (s["pts"], s["fgm"], s["fga"], s["3pa"]) == (4, 2, 2, 0)


def test_C2_three(b):
    b.call("Sam three")
    b.call("sam 3")
    s = b.player("Sam")
    assert (s["pts"], s["fgm"], s["fga"], s["3pm"], s["3pa"]) == (6, 2, 2, 2, 2)


def test_C3_misses(b):
    assert b.call("Maya miss two")["event"] == "2pa"
    assert b.call("maya miss 3")["event"] == "3pa"
    s = b.player("Maya")
    assert (s["pts"], s["fgm"], s["fga"], s["3pm"], s["3pa"]) == (0, 0, 2, 0, 1)


def test_C4_free_throws(b):
    assert b.call("Lee free throw")["event"] == "ftm"
    assert b.call("Lee ft")["event"] == "ftm"
    assert b.call("Lee miss free throw")["event"] == "fta"
    assert b.call("lee miss ft")["event"] == "fta"
    s = b.player("Lee")
    assert (s["pts"], s["ftm"], s["fta"], s["fga"]) == (2, 2, 4, 0)


@pytest.mark.parametrize("words,key", [("board", "reb"), ("rebound", "reb"), ("assist", "ast"),
                                       ("dime", "ast"), ("steal", "stl"), ("block", "blk"),
                                       ("turnover", "tov"), ("to", "tov")])
def test_C5_counting_stats(b, words, key):
    r = b.call(f"Kai {words}")
    assert r == {"ok": True, "player": "Kai", "event": key}
    assert b.player("Kai")[key] == 1
    assert b.player("Kai")["pts"] == 0


def test_C6_foul_both_orders(b):
    assert b.call("foul Kai") == {"ok": True, "player": "Kai", "event": "pf"}
    assert b.call("Kai foul")["event"] == "pf"
    assert b.player("Kai")["pf"] == 2


def test_C7_and_one(b):
    assert b.call("Maya and one")["event"] == "and1"
    b.call("Maya and 1")
    s = b.player("Maya")
    assert (s["pts"], s["fgm"], s["fga"], s["ftm"], s["fta"], s["3pa"]) == (6, 2, 2, 2, 2, 0)


def test_C8_undo_reverses_last(b):
    b.call("Kai three")
    b.call("Kai two")
    assert b.call("undo") == {"ok": True, "player": "Kai", "event": "undo"}
    assert b.player("Kai")["pts"] == 3


def test_C8_undo_repeatable_to_start(b):
    b.call("Kai three")
    b.call("Sam two")
    assert b.call("undo")["player"] == "Sam"
    assert b.call("undo")["player"] == "Kai"
    assert b.call("undo") == {"ok": False, "error": "nothing_to_undo"}
    assert b.team_score("Home") == 0 and b.team_score("Away") == 0


def test_C8_undo_skips_rejected_calls(b):
    b.call("Kai two")
    assert b.call("Zed two")["ok"] is False
    assert b.call("Kai banana")["ok"] is False
    b.call("undo")
    assert b.player("Kai")["pts"] == 0


def test_C8_undo_and_one_fully(b):
    b.call("Kai and one")
    b.call("undo")
    assert all(v == 0 for k, v in b.player("Kai").items() if k != "on_court")


def test_C8_undo_nothing_at_start(b):
    assert b.call("UNDO") == {"ok": False, "error": "nothing_to_undo"}


def test_C9_sub_swaps(b):
    assert b.call("sub Bea for Kai") == {"ok": True, "player": "Bea", "event": "sub"}
    assert b.player("Bea")["on_court"] is True
    assert b.player("Kai")["on_court"] is False
    assert b.call("Bea two")["ok"] is True
    assert b.call("Kai two") == {"ok": False, "error": "not_on_court"}


def test_C9_undo_sub(b):
    b.call("sub Bea for Kai")
    assert b.call("undo") == {"ok": True, "player": "Bea", "event": "undo"}
    assert b.player("Kai")["on_court"] is True
    assert b.player("Bea")["on_court"] is False


def test_N1_prefix(b):
    assert b.call("may two")["player"] == "Maya"
    assert b.player("may")["pts"] == 2
    assert b.call("sa two")["player"] == "Sam"


def test_N1_exact_beats_prefix(b):
    assert b.call("jo two")["player"] == "Jo"
    assert b.call("jor two")["player"] == "Jordan"


def test_N1_ambiguous(b):
    # "Ma" matches Maya and Max
    b2 = BoxScore({"A": ["Maya", "Max"], "B": ["Zoe"]})
    assert b2.call("ma two") == {"ok": False, "error": "ambiguous_player"}
    assert b2.player("may")["pts"] == 0


def test_N1_one_letter_prefix_rejected(b):
    assert b.call("k two") == {"ok": False, "error": "unknown_player"}


def test_V2_unknown_player(b):
    assert b.call("Zed two") == {"ok": False, "error": "unknown_player"}


@pytest.mark.parametrize("line", ["", "   ", "Kai", "Kai four", "Kai miss", "two Kai",
                                  "sub Bea Kai", "Kai two three", "undo now"])
def test_V2_bad_call(b, line):
    assert b.call(line) == {"ok": False, "error": "bad_call"}
    assert b.team_score("Home") == 0


def test_R2_case_and_spaces(b):
    assert b.call("  KAI    Miss   Three ")["event"] == "3pa"
    assert b.call("SAM AND ONE")["event"] == "and1"


def test_P1_first_five_on_court(b):
    assert [n for n in ROSTER["Home"] if b.player(n)["on_court"]] == ["Kai", "Maya", "Jo", "Jordan", "Ana"]
    assert all(b.player(n)["on_court"] for n in ROSTER["Away"])


def test_P2_bench_player_rejected(b):
    assert b.call("Bea two") == {"ok": False, "error": "not_on_court"}
    assert b.call("foul Cy") == {"ok": False, "error": "not_on_court"}
    assert b.player("Bea")["pts"] == 0


def test_P3_sub_cross_team(b):
    assert b.call("sub Bea for Sam") == {"ok": False, "error": "bad_call"}


def test_P3_sub_in_already_on(b):
    assert b.call("sub Maya for Kai") == {"ok": False, "error": "not_on_court"}


def test_P3_sub_out_on_bench(b):
    assert b.call("sub Bea for Cy") == {"ok": False, "error": "not_on_court"}


def test_P4_fifth_foul_fouls_out(b):
    for _ in range(4):
        assert b.call("foul Kai")["ok"]
    assert b.player("Kai")["on_court"] is True
    assert b.call("foul Kai") == {"ok": True, "player": "Kai", "event": "pf"}
    assert b.player("Kai")["on_court"] is False
    assert b.player("Kai")["pf"] == 5
    assert b.call("Kai two") == {"ok": False, "error": "fouled_out"}


def test_P4_fouled_out_cannot_sub_back(b):
    for _ in range(5):
        b.call("foul Kai")
    assert b.call("sub Bea for Maya")["ok"]
    b.call("undo")
    assert b.call("sub Kai for Maya") == {"ok": False, "error": "fouled_out"}


def test_P4_undo_fifth_foul_restores(b):
    for _ in range(5):
        b.call("foul Kai")
    assert b.call("undo")["player"] == "Kai"
    assert b.player("Kai")["on_court"] is True
    assert b.player("Kai")["pf"] == 4
    assert b.call("Kai two")["ok"] is True


def test_P4_fouled_out_spot_can_be_filled(b):
    for _ in range(5):
        b.call("foul Kai")
    # Kai is off court; Bea comes in for Maya, leaving 4 + Bea; then Cy for Jo works too
    assert b.call("sub Bea for Maya")["ok"]
    assert b.call("sub Cy for Jo")["ok"]


def test_Q1_player_keys(b):
    s = b.player("Kai")
    assert set(s) == {"pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta", "reb", "ast", "stl", "blk", "tov", "pf", "on_court"}


def test_Q1_player_unknown_raises(b):
    with pytest.raises(KeyError):
        b.player("Zed")
    b2 = BoxScore({"A": ["Maya", "Max"]})
    with pytest.raises(KeyError):
        b2.player("ma")


def test_Q2_team_score(b):
    b.call("Kai three")
    b.call("Maya and one")
    b.call("Sam ft")
    assert b.team_score("home") == 6
    assert b.team_score("AWAY") == 1
    with pytest.raises(KeyError):
        b.team_score("Nope")


def test_V1_roster_spelling(b):
    assert b.call("MAYA two")["player"] == "Maya"


def test_V2_rejected_changes_nothing(b):
    b.call("Kai two")
    before = b.player("Kai")
    b.call("Bea two")
    b.call("sub Kai for Bea")
    assert b.player("Kai") == before


def test_R1_small_roster_all_on(b):
    b2 = BoxScore({"A": ["X1", "Y2", "Z3"], "B": ["Q1"]})
    assert b2.player("X1")["on_court"] and b2.player("Q1")["on_court"]
