"""Visible tests for courtside_box (spec T1). Expected values worked out by hand from SPEC.md."""
import pytest

from courtside_box import BoxScore

R = {
    "Home": ["Kai", "Maya", "Jo", "Jordan", "Max", "Ben"],
    "Away": ["Sam", "Lee", "Tess", "Uma", "Vic", "Wes"],
}
# On court at start: Kai Maya Jo Jordan Max / Sam Lee Tess Uma Vic. Bench: Ben, Wes.

STAT_KEYS = ["pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta", "reb", "ast", "stl", "blk", "tov", "pf"]


def ok(player, event):
    return {"ok": True, "player": player, "event": event}


def err(code):
    return {"ok": False, "error": code}


def stats(b, name):
    p = b.player(name)
    return {k: p[k] for k in STAT_KEYS}


def expect(**kw):
    d = {k: 0 for k in STAT_KEYS}
    d.update({k.replace("_3", "3"): v for k, v in kw.items()})
    return d


ZERO = expect()


@pytest.fixture
def b():
    return BoxScore({k: list(v) for k, v in R.items()})


def foul_out_jo(b):
    for _ in range(5):
        assert b.call("foul jo") == ok("Jo", "pf")


# ---------------- R1 / R2 ----------------

def test_R1_roster_players_across_teams(b):
    assert b.call("kai two") == ok("Kai", "2pm")
    assert b.call("sam two") == ok("Sam", "2pm")
    assert b.team_score("Home") == 2
    assert b.team_score("Away") == 2


def test_R2_case_insensitive_words_and_names(b):
    assert b.call("KAI TWO") == ok("Kai", "2pm")
    assert b.call("kAi ThReE") == ok("Kai", "3pm")
    assert stats(b, "kai")["pts"] == 5


def test_R2_extra_spaces_ignored(b):
    assert b.call("  KAI   2 ") == ok("Kai", "2pm")
    assert b.call("lee   free    throw") == ok("Lee", "ftm")
    assert b.call("  maya  and   one  ") == ok("Maya", "and1")


def test_R2_roster_spelling_mixed_case():
    b = BoxScore({"A": ["McKenzie", "DeShawn"], "B": ["Ola"]})
    assert b.call("mckenzie two") == ok("McKenzie", "2pm")
    assert b.call("DESHAWN board") == ok("DeShawn", "reb")


# ---------------- C1 ----------------

def test_C1_two_word(b):
    assert b.call("Kai two") == ok("Kai", "2pm")
    assert stats(b, "Kai") == expect(pts=2, fgm=1, fga=1)


def test_C1_two_digit(b):
    assert b.call("kai 2") == ok("Kai", "2pm")
    assert stats(b, "Kai") == expect(pts=2, fgm=1, fga=1)
    assert b.team_score("Home") == 2


# ---------------- C2 ----------------

def test_C2_three_word(b):
    assert b.call("sam three") == ok("Sam", "3pm")
    assert stats(b, "Sam") == {**ZERO, "pts": 3, "fgm": 1, "fga": 1, "3pm": 1, "3pa": 1}


def test_C2_three_digit(b):
    assert b.call("sam 3") == ok("Sam", "3pm")
    assert b.team_score("Away") == 3


# ---------------- C3 ----------------

def test_C3_miss_two(b):
    assert b.call("kai miss two") == ok("Kai", "2pa")
    assert b.call("kai miss 2") == ok("Kai", "2pa")
    assert stats(b, "Kai") == expect(fga=2)


def test_C3_miss_three(b):
    assert b.call("kai miss three") == ok("Kai", "3pa")
    assert b.call("kai miss 3") == ok("Kai", "3pa")
    assert stats(b, "Kai") == {**ZERO, "fga": 2, "3pa": 2}


# ---------------- C4 ----------------

def test_C4_free_throw_made(b):
    assert b.call("lee free throw") == ok("Lee", "ftm")
    assert b.call("lee ft") == ok("Lee", "ftm")
    assert stats(b, "Lee") == expect(pts=2, ftm=2, fta=2)


def test_C4_free_throw_missed(b):
    assert b.call("lee miss ft") == ok("Lee", "fta")
    assert b.call("lee miss free throw") == ok("Lee", "fta")
    assert stats(b, "Lee") == expect(fta=2)
    assert b.team_score("Away") == 0


# ---------------- C5 ----------------

def test_C5_counting_stats(b):
    calls = [
        ("kai board", "reb"), ("kai rebound", "reb"), ("kai assist", "ast"),
        ("kai dime", "ast"), ("kai steal", "stl"), ("kai block", "blk"),
        ("kai turnover", "tov"), ("kai to", "tov"),
    ]
    for line, ev in calls:
        assert b.call(line) == ok("Kai", ev)
    assert stats(b, "Kai") == expect(reb=2, ast=2, stl=1, blk=1, tov=2)


# ---------------- C6 ----------------

def test_C6_foul_both_orders(b):
    assert b.call("foul jo") == ok("Jo", "pf")
    assert b.call("Jo foul") == ok("Jo", "pf")
    p = b.player("Jo")
    assert p["pf"] == 2
    assert p["on_court"] is True
    assert stats(b, "Jo") == expect(pf=2)


# ---------------- C7 ----------------

def test_C7_and_one(b):
    assert b.call("maya and one") == ok("Maya", "and1")
    assert stats(b, "Maya") == expect(pts=3, fgm=1, fga=1, ftm=1, fta=1)


def test_C7_and_1_digit(b):
    assert b.call("maya and 1") == ok("Maya", "and1")
    assert b.team_score("home") == 3


# ---------------- C8 ----------------

def test_C8_undo_on_fresh_box(b):
    assert b.call("undo") == err("nothing_to_undo")


def test_C8_undo_repeatable_to_start(b):
    b.call("kai two")
    b.call("sam three")
    assert b.call("undo") == ok("Sam", "undo")
    assert stats(b, "Sam") == ZERO
    assert stats(b, "Kai") == expect(pts=2, fgm=1, fga=1)
    assert b.call("undo") == ok("Kai", "undo")
    assert b.call("undo") == err("nothing_to_undo")
    assert stats(b, "Kai") == ZERO
    assert b.team_score("Home") == 0 and b.team_score("Away") == 0


def test_C8_undo_and_one_case_insensitive(b):
    b.call("maya and one")
    assert b.call("UNDO") == ok("Maya", "undo")
    assert stats(b, "Maya") == ZERO
    assert b.team_score("Home") == 0


def test_C8_undo_each_event_type(b):
    for line in ["kai three", "kai miss three", "kai miss ft", "kai ft", "kai board",
                 "kai dime", "kai steal", "kai block", "kai to", "foul kai"]:
        b.call(line)
    for _ in range(10):
        assert b.call("undo") == ok("Kai", "undo")
    assert stats(b, "Kai") == ZERO
    assert b.call("undo") == err("nothing_to_undo")


def test_C8_undo_then_new_call(b):
    b.call("kai two")
    b.call("undo")
    b.call("jo three")
    assert b.call("undo") == ok("Jo", "undo")
    assert b.call("undo") == err("nothing_to_undo")


def test_C8_undo_with_extra_words_is_bad_call(b):
    b.call("kai two")
    assert b.call("undo now") == err("bad_call")
    assert stats(b, "Kai")["pts"] == 2


# ---------------- C9 ----------------

def test_C9_sub_basic(b):
    assert b.call("sub ben for kai") == ok("Ben", "sub")
    assert b.player("Ben")["on_court"] is True
    assert b.player("Kai")["on_court"] is False
    assert b.call("kai two") == err("not_on_court")
    assert b.call("ben two") == ok("Ben", "2pm")


def test_C9_sub_case_spaces_prefix(b):
    assert b.call("SUB  be FOR  kai") == ok("Ben", "sub")


def test_C9_undo_sub(b):
    b.call("sub ben for kai")
    assert b.call("undo") == ok("Ben", "undo")
    assert b.player("Kai")["on_court"] is True
    assert b.player("Ben")["on_court"] is False


def test_C9_sub_back_and_forth(b):
    assert b.call("sub ben for kai") == ok("Ben", "sub")
    assert b.call("sub kai for ben") == ok("Kai", "sub")
    assert b.player("Kai")["on_court"] is True
    assert b.player("Ben")["on_court"] is False


# ---------------- N1 / N2 ----------------

def test_N1_unique_prefix(b):
    assert b.call("may two") == ok("Maya", "2pm")
    assert b.call("ka board") == ok("Kai", "reb")


def test_N1_ambiguous_prefix(b):
    assert b.call("ma two") == err("ambiguous_player")


def test_N1_ambiguous_includes_bench_player():
    b = BoxScore({"A": ["Maya", "P2", "P3", "P4", "P5", "Max"], "B": ["Zed"]})
    # Max is on the bench but the prefix still matches more than one player
    assert b.call("ma two") == err("ambiguous_player")


def test_N1_ambiguous_across_teams():
    b = BoxScore({"A": ["Maya"], "B": ["Max"]})
    assert b.call("ma two") == err("ambiguous_player")


def test_N1_exact_beats_longer_prefix(b):
    assert b.call("jo two") == ok("Jo", "2pm")
    assert b.call("JO two") == ok("Jo", "2pm")
    assert b.call("jor two") == ok("Jordan", "2pm")
    assert stats(b, "Jo")["pts"] == 4
    assert stats(b, "Jordan")["pts"] == 2


def test_N1_one_letter_prefix_rejected(b):
    r = b.call("k two")
    assert r["ok"] is False
    assert r["error"] == "unknown_player"
    assert stats(b, "Kai") == ZERO


def test_N1_no_match_unknown(b):
    assert b.call("zed two") == err("unknown_player")
    assert b.call("kaiz two") == err("unknown_player")


def test_N2_multi_word_name_is_not_a_call(b):
    # names are single words, so "kai maya two" doesn't match the grammar
    assert b.call("kai maya two") == err("bad_call")


# ---------------- V1 ----------------

def test_V1_event_strings(b):
    cases = [
        ("kai two", "2pm"), ("kai three", "3pm"), ("kai miss two", "2pa"),
        ("kai miss three", "3pa"), ("kai ft", "ftm"), ("kai miss ft", "fta"),
        ("kai board", "reb"), ("kai assist", "ast"), ("kai steal", "stl"),
        ("kai block", "blk"), ("kai turnover", "tov"), ("kai foul", "pf"),
        ("kai and one", "and1"), ("undo", "undo"), ("sub ben for maya", "sub"),
    ]
    for line, ev in cases:
        r = b.call(line)
        assert r["ok"] is True, line
        assert r["event"] == ev, line


def test_V1_player_is_roster_spelling_from_prefix(b):
    assert b.call("JORD steal") == ok("Jordan", "stl")


# ---------------- V2 ----------------

def test_V2_empty_lines_bad_call(b):
    assert b.call("") == err("bad_call")
    assert b.call("   ") == err("bad_call")


@pytest.mark.parametrize("line", [
    "kai dunk", "kai", "kai miss", "kai free", "kai and two", "kai miss board",
    "two kai", "kai two extra", "foul", "sub", "sub ben kai", "sub ben for", "sub for kai",
])
def test_V2_bad_call_shapes(b, line):
    assert b.call(line) == err("bad_call")


def test_V2_bad_grammar_before_unknown_name(b):
    assert b.call("zed dunk") == err("bad_call")


def test_V2_rejected_call_not_undoable(b):
    assert b.call("ma two") == err("ambiguous_player")
    assert b.call("undo") == err("nothing_to_undo")


def test_V2_rejected_between_accepted(b):
    b.call("kai two")
    assert b.call("ben two") == err("not_on_court")
    assert b.call("undo") == ok("Kai", "undo")
    assert stats(b, "Kai")["pts"] == 0


def test_V2_rejected_changes_nothing(b):
    b.call("ben two")
    b.call("zed two")
    b.call("sub wes for kai")
    assert stats(b, "Ben") == ZERO
    assert b.team_score("Home") == 0
    assert b.player("Kai")["on_court"] is True
    assert b.player("Wes")["on_court"] is False


# ---------------- P1 ----------------

def test_P1_first_five_on_court(b):
    for n in ["Kai", "Maya", "Jo", "Jordan", "Max", "Sam", "Lee", "Tess", "Uma", "Vic"]:
        assert b.player(n)["on_court"] is True, n
    assert b.player("Ben")["on_court"] is False
    assert b.player("Wes")["on_court"] is False


def test_P1_five_or_fewer_all_on_court():
    b = BoxScore({"A": ["Xa", "Xb", "Xc"], "B": ["Ya"]})
    for n in ["Xa", "Xb", "Xc", "Ya"]:
        assert b.player(n)["on_court"] is True
    assert b.call("xa two") == ok("Xa", "2pm")


# ---------------- P2 ----------------

def test_P2_bench_player_stat_rejected(b):
    assert b.call("ben two") == err("not_on_court")
    assert stats(b, "Ben") == ZERO


def test_P2_bench_player_foul_rejected(b):
    assert b.call("foul wes") == err("not_on_court")
    assert b.call("wes foul") == err("not_on_court")
    assert stats(b, "Wes") == ZERO


# ---------------- P3 ----------------

def test_P3_different_teams_bad_call(b):
    assert b.call("sub wes for kai") == err("bad_call")


def test_P3_in_already_on_court(b):
    assert b.call("sub maya for kai") == err("not_on_court")


def test_P3_out_not_on_court(b):
    b.call("sub ben for kai")
    assert b.call("sub max for kai") == err("not_on_court")


def test_P3_name_errors(b):
    assert b.call("sub ma for kai") == err("ambiguous_player")
    assert b.call("sub ben for zed") == err("unknown_player")


def test_P3_same_player(b):
    assert b.call("sub kai for kai") == err("not_on_court")


# ---------------- P4 ----------------

def test_P4_four_fouls_still_on_court(b):
    for _ in range(4):
        assert b.call("foul jo") == ok("Jo", "pf")
    assert b.player("Jo")["pf"] == 4
    assert b.player("Jo")["on_court"] is True


def test_P4_fifth_foul_fouls_out(b):
    foul_out_jo(b)
    p = b.player("Jo")
    assert p["pf"] == 5
    assert p["on_court"] is False


def test_P4_later_calls_fouled_out(b):
    foul_out_jo(b)
    assert b.call("jo two") == err("fouled_out")
    assert b.call("foul jo") == err("fouled_out")
    assert b.call("jo board") == err("fouled_out")
    assert stats(b, "Jo") == expect(pf=5)


def test_P4_sub_fouled_out_player_in(b):
    foul_out_jo(b)
    assert b.call("sub jo for kai") == err("fouled_out")
    assert b.player("Kai")["on_court"] is True


def test_P4_fouled_out_as_out(b):
    foul_out_jo(b)
    assert b.call("sub ben for jo") == err("not_on_court")


def test_P4_sub_in_for_fouled_out_team(b):
    foul_out_jo(b)
    # bench player can still come in for an on-court teammate
    assert b.call("sub ben for kai") == ok("Ben", "sub")


def test_P4_undo_fifth_foul(b):
    foul_out_jo(b)
    assert b.call("undo") == ok("Jo", "undo")
    p = b.player("Jo")
    assert p["pf"] == 4
    assert p["on_court"] is True
    assert b.call("jo two") == ok("Jo", "2pm")


def test_P4_undo_twice(b):
    foul_out_jo(b)
    b.call("undo")
    b.call("undo")
    assert b.player("Jo")["pf"] == 3
    assert b.player("Jo")["on_court"] is True


def test_P4_refoul_after_undo(b):
    foul_out_jo(b)
    b.call("undo")
    assert b.call("jo foul") == ok("Jo", "pf")
    assert b.player("Jo")["on_court"] is False
    assert b.call("jo two") == err("fouled_out")


def test_P4_prefix_neighbour_unaffected(b):
    foul_out_jo(b)
    assert b.call("jo two") == err("fouled_out")
    assert b.call("jor two") == ok("Jordan", "2pm")


def test_P4_undo_sub_then_foul(b):
    foul_out_jo(b)
    b.call("sub ben for kai")
    assert b.call("undo") == ok("Ben", "undo")
    assert b.call("undo") == ok("Jo", "undo")
    for n in ["Kai", "Maya", "Jo", "Jordan", "Max"]:
        assert b.player(n)["on_court"] is True, n
    assert b.player("Ben")["on_court"] is False


def test_P4_fouled_out_points_still_count(b):
    b.call("jo three")
    foul_out_jo(b)
    assert b.team_score("Home") == 3
    assert b.player("Jo")["pts"] == 3


# ---------------- Q1 ----------------

def test_Q1_player_keys_and_types(b):
    p = b.player("MAY")
    for k in STAT_KEYS:
        assert k in p
        assert type(p[k]) is int and p[k] == 0
    assert p["on_court"] is True
    assert type(p["on_court"]) is bool


@pytest.mark.parametrize("name", ["ma", "zed", "k", ""])
def test_Q1_bad_names_raise(b, name):
    with pytest.raises(KeyError):
        b.player(name)


def test_Q1_exact_name_wins(b):
    b.call("jordan two")
    assert b.player("jo")["pts"] == 0
    assert b.player("jor")["pts"] == 2


def test_Q1_bench_player_queryable(b):
    p = b.player("wes")
    assert p["on_court"] is False
    assert p["pts"] == 0


# ---------------- Q2 ----------------

def test_Q2_team_score_case_insensitive(b):
    b.call("kai two")
    b.call("jo three")
    b.call("maya ft")
    b.call("sam two")
    assert b.team_score("Home") == 6
    assert b.team_score("HOME") == 6
    assert b.team_score("away") == 2


def test_Q2_unknown_team_raises(b):
    with pytest.raises(KeyError):
        b.team_score("Visitors")


def test_Q2_includes_benched_player_points(b):
    b.call("kai three")
    b.call("sub ben for kai")
    b.call("ben two")
    assert b.team_score("Home") == 5


def test_P4_sub_fouled_out_in_beats_bad_out(b):
    foul_out_jo(b)
    assert b.call("sub jo for zz") == err("fouled_out")
