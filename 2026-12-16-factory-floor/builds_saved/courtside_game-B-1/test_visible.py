"""Visible tests for courtside_game (spec M1). Expected values worked out by hand from SPEC.md."""
import pytest

from courtside_game import Game

R = {
    "Home": ["Ann", "Annika", "Bo", "Cy", "Di", "Ed", "Flo"],
    "Away": ["Gus", "Hal", "Ivy", "Jo", "Kat", "Lu", "Edna"],
}
HOME_START = ["Ann", "Annika", "Bo", "Cy", "Di"]
AWAY_START = ["Gus", "Hal", "Ivy", "Jo", "Kat"]
STARTERS = HOME_START + AWAY_START
COUNTERS = ["pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta", "reb", "ast", "stl", "tov", "pf"]


def new(**kw):
    return Game({k: list(v) for k, v in R.items()}, **kw)


def OK(p, e):
    return {"ok": True, "player": p, "event": e}


def ERR(x):
    return {"ok": False, "error": x}


def counters(g, name):
    p = g.player(name)
    return {k: p[k] for k in COUNTERS}


def zero(**over):
    d = {k: 0 for k in COUNTERS}
    d.update(over)
    return d


def row(name, mn, pts, fg, p3, ft, reb, ast, pf):
    return (name.ljust(10) + " " + mn.rjust(5) + " " + str(pts).rjust(3) + " " + fg.rjust(5) + " "
            + p3.rjust(5) + " " + ft.rjust(5) + " " + str(reb).rjust(3) + " " + str(ast).rjust(3)
            + " " + str(pf).rjust(2))


HEADER = "NAME         MIN PTS    FG    3P    FT REB AST PF"


# ---------------------------------------------------------------- R (roster, matching)

def test_R1_home_is_first_key():
    g = Game({"Zeta": ["Ann"], "Alpha": ["Bo"]})
    assert g.report().split("\n")[0] == "Zeta 0 - 0 Alpha  Q1 10:00"
    assert list(g.state()["on_court"].keys()) == ["Zeta", "Alpha"]


def test_R2_case_insensitive_and_spaces():
    g = new()
    assert g.call("  ann    two  ", "9:00") == OK("Ann", "2pm")
    assert g.call("ANN   MISS   Two", "9:00") == OK("Ann", "2pa")
    assert g.call("FOUL   gus", "9:00") == {"ok": True, "player": "Gus", "event": "pf", "bonus": False}
    r = g.call("timeout   HOME", "9:00")
    assert r == {"ok": True, "player": None, "event": "timeout", "team": "Home", "left": 3}


# ---------------------------------------------------------------- C (stat calls)

def test_C_two():
    g = new()
    assert g.call("Ann two", "9:50") == OK("Ann", "2pm")
    assert g.call("Ann 2", "9:50") == OK("Ann", "2pm")
    assert counters(g, "Ann") == zero(pts=4, fgm=2, fga=2)


def test_C_three():
    g = new()
    assert g.call("ann 3", "9:50") == OK("Ann", "3pm")
    assert g.call("Ann three", "9:50") == OK("Ann", "3pm")
    assert counters(g, "Ann") == zero(pts=6, fgm=2, fga=2, **{"3pm": 2, "3pa": 2})


def test_C_miss_two():
    g = new()
    assert g.call("ANN miss two", "9:50") == OK("Ann", "2pa")
    assert g.call("Ann miss 2", "9:50") == OK("Ann", "2pa")
    assert counters(g, "Ann") == zero(fga=2)


def test_C_miss_three():
    g = new()
    assert g.call("Ann miss three", "9:50") == OK("Ann", "3pa")
    assert g.call("Ann miss 3", "9:50") == OK("Ann", "3pa")
    assert counters(g, "Ann") == zero(fga=2, **{"3pa": 2})


def test_C_free_throw():
    g = new()
    assert g.call("Ann free throw", "9:50") == OK("Ann", "ftm")
    assert g.call("ann ft", "9:50") == OK("Ann", "ftm")
    assert counters(g, "Ann") == zero(pts=2, ftm=2, fta=2)


def test_C_miss_free_throw():
    g = new()
    assert g.call("Ann miss free throw", "9:50") == OK("Ann", "fta")
    assert g.call("Ann miss ft", "9:50") == OK("Ann", "fta")
    assert counters(g, "Ann") == zero(fta=2)


def test_C_other_stats():
    g = new()
    assert g.call("Ann board", "9:50") == OK("Ann", "reb")
    assert g.call("Ann rebound", "9:50") == OK("Ann", "reb")
    assert g.call("Ann assist", "9:50") == OK("Ann", "ast")
    assert g.call("Ann steal", "9:50") == OK("Ann", "stl")
    assert g.call("Ann turnover", "9:50") == OK("Ann", "tov")
    assert counters(g, "Ann") == zero(reb=2, ast=1, stl=1, tov=1)


def test_C_foul():
    g = new()
    assert g.call("foul Gus", "9:00") == {"ok": True, "player": "Gus", "event": "pf", "bonus": False}
    assert counters(g, "Gus") == zero(pf=1)
    assert g.state()["team_fouls"] == {"Home": 0, "Away": 1}


def test_C_name_ambiguous_prefix():
    g = new()
    assert g.call("an two", "9:00") == ERR("ambiguous_player")


def test_C_name_unknown():
    g = new()
    assert g.call("a two", "9:00") == ERR("unknown_player")
    assert g.call("Zed two", "9:00") == ERR("unknown_player")
    assert g.call("Annikas two", "9:00") == ERR("unknown_player")


def test_C_name_unique_prefix_and_exact_beats_prefix():
    g = new()
    assert g.call("anni two", "9:00") == OK("Annika", "2pm")
    assert g.call("ann two", "9:00") == OK("Ann", "2pm")
    assert g.call("gu two", "9:00") == OK("Gus", "2pm")
    assert g.player("Annika")["pts"] == 2
    assert g.player("Ann")["pts"] == 2
    assert g.player("Gus")["pts"] == 2


def test_C_name_exact_beats_prefix_bench():
    g = new()
    # exact "Ed" (bench) beats prefix of Edna
    assert g.call("ed two", "9:00") == ERR("not_on_court")
    assert g.call("edn two", "9:00") == ERR("not_on_court")


def test_C1_not_on_court():
    g = new()
    assert g.call("Flo two", "9:00") == ERR("not_on_court")
    assert g.call("foul Lu", "9:00") == ERR("not_on_court")
    assert g.call("Lu board", "9:00") == ERR("not_on_court")
    assert g.player("Flo")["pts"] == 0
    assert g.state()["team_fouls"] == {"Home": 0, "Away": 0}


def test_C1_fouled_out_checked_first():
    g = new()
    for c in ["9:00", "8:00", "7:00", "6:00", "5:00"]:
        g.call("foul Ann", c)
    assert g.call("Ann two", "4:00") == ERR("fouled_out")
    assert g.call("foul Ann", "4:00") == ERR("fouled_out")
    assert g.call("ann board", "4:00") == ERR("fouled_out")


# ---------------------------------------------------------------- K (clock)

@pytest.mark.parametrize("clock", ["9:5", "09:50", "9:60", "10:01", "abc", "-1:00", "9:00:00", "", "9", ":30"])
def test_K1_bad_clock_format(clock):
    g = new()
    assert g.call("Ann two", clock) == ERR("bad_clock")
    assert g.player("Ann")["pts"] == 0


def test_K1_valid_clocks():
    g = new()
    assert g.call("Ann two", "10:00") == OK("Ann", "2pm")
    assert g.call("Ann two", "0:07") == OK("Ann", "2pm")
    assert g.call("Ann two", "0:00") == OK("Ann", "2pm")


def test_K1_period_length_limit():
    g = new(period_len=300)
    assert g.call("Ann two", "5:01") == ERR("bad_clock")
    assert g.call("Ann two", "5:00") == OK("Ann", "2pm")
    assert g.state()["clock"] == "5:00"


def test_K2_clock_never_goes_up():
    g = new()
    assert g.call("Ann two", "5:00") == OK("Ann", "2pm")
    assert g.call("Ann two", "5:01") == ERR("bad_clock")
    assert g.call("Ann two", "5:00") == OK("Ann", "2pm")
    assert g.call("Ann two", "4:59") == OK("Ann", "2pm")
    assert g.player("Ann")["pts"] == 6


def test_K2_first_call_any_valid_clock():
    g = new()
    assert g.call("Ann two", "3:00") == OK("Ann", "2pm")
    g.call("end period", "0:00")
    assert g.call("Ann two", "10:00") == OK("Ann", "2pm")


def test_K3_end_period():
    g = new()
    assert g.call("end period", "0:01") == ERR("bad_clock")
    assert g.state()["period"] == 1
    assert g.call("END   period", "0:00") == {"ok": True, "player": None, "event": "end_period",
                                               "game_over": False}
    st = g.state()
    assert st["period"] == 2
    assert st["clock"] == "10:00"
    assert g.call("Ann two", "10:00") == OK("Ann", "2pm")


def test_K3_regulation_ends_game_when_not_tied():
    g = new()
    g.call("Ann two", "9:00")
    for i in range(3):
        assert g.call("end period", "0:00")["game_over"] is False
    assert g.state()["period"] == 4
    assert g.call("end period", "0:00") == {"ok": True, "player": None, "event": "end_period",
                                             "game_over": True}
    assert g.state()["game_over"] is True
    assert g.report().split("\n")[0] == "Home 2 - 0 Away  FINAL"


def test_K3_overtime_when_tied():
    g = new(periods=1)
    assert g.call("end period", "0:00") == {"ok": True, "player": None, "event": "end_period",
                                             "game_over": False}
    st = g.state()
    assert st["period"] == 2
    assert st["clock"] == "5:00"
    assert st["game_over"] is False
    assert g.call("Ann two", "5:01") == ERR("bad_clock")
    assert g.call("Ann two", "5:00") == OK("Ann", "2pm")
    assert g.report().split("\n")[0] == "Home 2 - 0 Away  OT1 5:00"
    assert g.call("end period", "0:00")["game_over"] is True
    assert g.report().split("\n")[0] == "Home 2 - 0 Away  FINAL (OT)"


def test_K3_double_overtime():
    g = new(periods=1)
    g.call("end period", "0:00")
    assert g.call("end period", "0:00")["game_over"] is False
    assert g.state()["period"] == 3
    assert g.report().split("\n")[0] == "Home 0 - 0 Away  OT2 5:00"
    assert g.call("Ann two", "6:00") == ERR("bad_clock")


def test_K3_tied_with_points_goes_to_ot():
    g = new(periods=1, ot_len=120)
    g.call("Ann two", "9:00")
    g.call("Gus two", "8:00")
    assert g.call("end period", "0:00")["game_over"] is False
    assert g.state()["clock"] == "2:00"


def test_K4_game_over_rejects_everything():
    g = new(periods=1)
    g.call("Ann two", "9:00")
    assert g.call("end period", "0:00")["game_over"] is True
    assert g.call("Ann two", "0:00") == ERR("game_over")
    assert g.call("garbage", "x") == ERR("game_over")
    assert g.call("undo", "0:00") == ERR("game_over")
    assert g.call("end period", "0:00") == ERR("game_over")
    st = g.state()
    assert st["game_over"] is True
    assert st["period"] == 1
    assert st["clock"] == "0:00"
    assert g.player("Ann")["pts"] == 2


def test_K5_rejected_call_changes_nothing():
    g = new()
    assert g.call("Ann two", "5:00") == OK("Ann", "2pm")
    assert g.call("Zed two", "3:00") == ERR("unknown_player")
    assert g.call("Flo two", "3:00") == ERR("not_on_court")
    assert g.state()["clock"] == "5:00"
    assert g.call("Ann two", "4:00") == OK("Ann", "2pm")
    for n in STARTERS:
        assert g.player(n)["sec"] == 360


def test_K5_rejected_timeout_and_sub_change_nothing():
    g = new()
    g.call("Ann two", "9:00")
    before = g.state()
    assert g.call("sub Lu for Ann", "8:00") == ERR("bad_call")
    assert g.call("timeout Nobody", "8:00") == ERR("bad_call")
    assert g.state() == before


# ---------------------------------------------------------------- S (subs, minutes)

def test_S1_starting_lineups():
    g = new()
    assert g.state()["on_court"] == {"Home": HOME_START, "Away": AWAY_START}
    for n in STARTERS:
        assert g.player(n)["on_court"] is True
    for n in ["Ed", "Flo", "Lu", "Edna"]:
        assert g.player(n)["on_court"] is False


def test_S1_fewer_than_five():
    g = Game({"A": ["P1", "P2", "P3"], "B": ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"]})
    assert g.state()["on_court"] == {"A": ["P1", "P2", "P3"], "B": ["Q1", "Q2", "Q3", "Q4", "Q5"]}


def test_S2_sub_ok():
    g = new()
    assert g.call("sub Ed for Ann", "8:00") == OK("Ed", "sub")
    assert g.state()["on_court"]["Home"] == ["Annika", "Bo", "Cy", "Di", "Ed"]
    assert g.player("Ann")["on_court"] is False
    assert g.player("Ed")["on_court"] is True
    assert g.call("sub edn for gus", "8:00") == OK("Edna", "sub")
    assert g.state()["on_court"]["Away"] == ["Hal", "Ivy", "Jo", "Kat", "Edna"]


def test_S2_sub_errors():
    g = new()
    assert g.call("sub Zed for Ann", "9:00") == ERR("unknown_player")
    assert g.call("sub Ed for Zed", "9:00") == ERR("unknown_player")
    assert g.call("sub Ed for an", "9:00") == ERR("ambiguous_player")
    assert g.call("sub an for Ed", "9:00") == ERR("ambiguous_player")
    assert g.call("sub Lu for Ann", "9:00") == ERR("bad_call")
    assert g.call("sub Ed for Flo", "9:00") == ERR("not_on_court")
    assert g.call("sub Bo for Ann", "9:00") == ERR("not_on_court")
    assert g.state()["on_court"]["Home"] == HOME_START


def test_S2_sub_fouled_out_order():
    g = new()
    for c in ["9:00", "8:00", "7:00", "6:00", "5:00"]:
        g.call("foul Ann", c)
    assert g.call("sub Ann for Bo", "4:00") == ERR("fouled_out")
    assert g.call("sub Ann for Lu", "4:00") == ERR("fouled_out")
    assert g.call("sub Ed for Ann", "4:00") == ERR("not_on_court")
    assert g.call("sub Ed for Bo", "4:00") == OK("Ed", "sub")


def test_S3_minutes_basic():
    g = new()
    g.call("Ann two", "9:00")
    for n in STARTERS:
        assert g.player(n)["sec"] == 60
    for n in ["Ed", "Flo", "Lu", "Edna"]:
        assert g.player(n)["sec"] == 0


def test_S3_end_of_period_and_carry_over():
    g = new()
    g.call("end period", "0:00")
    for n in STARTERS:
        assert g.player(n)["sec"] == 600
    g.call("Ann two", "10:00")
    assert g.player("Ann")["sec"] == 600
    g.call("Ann two", "9:00")
    assert g.player("Ann")["sec"] == 660
    assert g.player("Ed")["sec"] == 0


def test_S3_lineup_carries_over_after_sub():
    g = new()
    g.call("sub Ed for Ann", "4:00")
    g.call("end period", "0:00")
    assert g.player("Ann")["sec"] == 360
    assert g.player("Ed")["sec"] == 240
    g.call("Bo two", "9:00")
    assert g.player("Ann")["sec"] == 360
    assert g.player("Ed")["sec"] == 300
    assert g.state()["on_court"]["Home"] == ["Annika", "Bo", "Cy", "Di", "Ed"]


def test_S3b_sub_splits_time():
    g = new()
    assert g.call("sub Ed for Ann", "8:00") == OK("Ed", "sub")
    g.call("Bo two", "7:00")
    assert g.player("Ann")["sec"] == 120
    assert g.player("Ed")["sec"] == 60
    assert g.player("Bo")["sec"] == 180


def test_S3b_time_counts_to_last_accepted_clock():
    g = new()
    g.call("Ann two", "7:30")
    assert g.player("Gus")["sec"] == 150
    g.call("timeout Away", "7:00")
    assert g.player("Gus")["sec"] == 180


def test_S4_sec_is_int():
    g = new()
    g.call("Ann two", "9:13")
    s = g.player("Ann")["sec"]
    assert isinstance(s, int) and not isinstance(s, bool)
    assert s == 47


# ---------------------------------------------------------------- F (fouls, bonus)

def test_F1_team_fouls_count_and_reset():
    g = new()
    g.call("foul Ann", "9:00")
    g.call("foul Bo", "8:00")
    g.call("foul Gus", "8:00")
    assert g.state()["team_fouls"] == {"Home": 2, "Away": 1}
    g.call("end period", "0:00")
    assert g.state()["team_fouls"] == {"Home": 0, "Away": 0}
    assert g.player("Ann")["pf"] == 1


def test_F1_team_fouls_reset_in_overtime():
    g = new(periods=1)
    g.call("foul Ann", "9:00")
    g.call("end period", "0:00")
    assert g.state()["period"] == 2
    assert g.state()["team_fouls"] == {"Home": 0, "Away": 0}


def test_F2_bonus():
    g = new()
    for n in ["Ann", "Annika", "Bo", "Cy"]:
        assert g.call("foul " + n, "9:00") == {"ok": True, "player": n, "event": "pf", "bonus": False}
    assert g.call("foul Di", "9:00") == {"ok": True, "player": "Di", "event": "pf", "bonus": True}
    assert g.call("foul Ann", "9:00") == {"ok": True, "player": "Ann", "event": "pf", "bonus": True}
    assert g.call("foul Gus", "9:00") == {"ok": True, "player": "Gus", "event": "pf", "bonus": False}
    assert g.state()["team_fouls"] == {"Home": 6, "Away": 1}
    g.call("end period", "0:00")
    assert g.call("foul Ann", "9:00") == {"ok": True, "player": "Ann", "event": "pf", "bonus": False}


def test_F2_only_pf_has_bonus():
    g = new()
    for n in ["Ann", "Annika", "Bo", "Cy", "Di"]:
        g.call("foul " + n, "9:00")
    r = g.call("Ann two", "9:00")
    assert "bonus" not in r
    assert r == OK("Ann", "2pm")


def test_F3_foul_out():
    g = new()
    for c in ["9:00", "8:00", "7:00", "6:00"]:
        assert g.call("foul Ann", c)["ok"] is True
    assert g.call("foul Ann", "5:00") == {"ok": True, "player": "Ann", "event": "pf", "bonus": True}
    p = g.player("Ann")
    assert p["on_court"] is False
    assert p["fouled_out"] is True
    assert p["pf"] == 5
    assert p["sec"] == 300
    g.call("Bo two", "4:00")
    assert g.player("Ann")["sec"] == 300
    assert g.player("Bo")["sec"] == 360
    assert g.state()["on_court"]["Home"] == ["Annika", "Bo", "Cy", "Di"]


# ---------------------------------------------------------------- T (timeouts)

def test_T1_timeouts():
    g = new()
    for left in [3, 2, 1, 0]:
        assert g.call("timeout home", "9:00") == {"ok": True, "player": None, "event": "timeout",
                                                   "team": "Home", "left": left}
    assert g.call("timeout Home", "9:00") == ERR("no_timeouts")
    assert g.state()["timeouts_left"] == {"Home": 0, "Away": 4}
    g.call("end period", "0:00")
    assert g.state()["timeouts_left"] == {"Home": 0, "Away": 4}
    assert g.call("timeout Home", "9:00") == ERR("no_timeouts")


def test_T1_custom_timeouts_and_unknown_team():
    g = new(timeouts=1)
    assert g.call("timeout away", "9:00") == {"ok": True, "player": None, "event": "timeout",
                                               "team": "Away", "left": 0}
    assert g.call("timeout Away", "9:00") == ERR("no_timeouts")
    assert g.call("timeout Nobody", "9:00") == ERR("bad_call")
    assert g.call("timeout", "9:00") == ERR("bad_call")


# ---------------------------------------------------------------- U (undo)

def test_U1_undo_stat():
    g = new()
    g.call("Ann two", "9:00")
    assert g.call("undo", "8:30") == OK("Ann", "undo")
    p = g.player("Ann")
    assert (p["pts"], p["fgm"], p["fga"]) == (0, 0, 0)
    assert p["sec"] == 90
    assert g.state()["clock"] == "8:30"
    assert g.call("Ann two", "8:31") == ERR("bad_clock")


def test_U1_undo_sub():
    g = new()
    g.call("sub Ed for Ann", "5:00")
    assert g.call("undo", "3:00") == OK("Ed", "undo")
    assert g.player("Ann")["sec"] == 420
    assert g.player("Ann")["on_court"] is True
    assert g.player("Ed")["sec"] == 0
    assert g.player("Ed")["on_court"] is False
    assert g.state()["on_court"]["Home"] == HOME_START


def test_U1_undo_sub_after_later_call():
    g = new()
    g.call("sub Ed for Ann", "5:00")
    g.call("timeout Away", "3:00")
    assert g.call("undo", "3:00") == OK(None, "undo")
    assert g.call("undo", "3:00") == OK("Ed", "undo")
    assert g.player("Ann")["sec"] == 420
    assert g.player("Ed")["sec"] == 0


def test_U1_undo_last_call_keeps_earlier_sub():
    g = new()
    g.call("sub Ed for Ann", "5:00")
    g.call("Bo two", "4:00")
    assert g.call("undo", "3:00") == OK("Bo", "undo")
    assert g.player("Bo")["pts"] == 0
    assert g.player("Ed")["sec"] == 120
    assert g.player("Ann")["sec"] == 300
    assert g.player("Bo")["sec"] == 420


def test_U1_undo_foul_out():
    g = new()
    for _ in range(4):
        g.call("foul Ann", "9:00")
    g.call("foul Ann", "5:00")
    assert g.call("undo", "4:00") == OK("Ann", "undo")
    p = g.player("Ann")
    assert p["pf"] == 4
    assert p["on_court"] is True
    assert p["fouled_out"] is False
    assert p["sec"] == 360
    assert g.state()["team_fouls"]["Home"] == 4
    assert g.call("Ann two", "4:00") == OK("Ann", "2pm")


def test_U1_undo_timeout():
    g = new()
    g.call("timeout Away", "9:00")
    assert g.call("undo", "9:00") == OK(None, "undo")
    assert g.state()["timeouts_left"]["Away"] == 4


def test_U1_nothing_to_undo():
    g = new()
    assert g.call("undo", "10:00") == ERR("nothing_to_undo")
    assert g.state()["clock"] == "10:00"
    g.call("Ann two", "9:00")
    g.call("end period", "0:00")
    assert g.call("undo", "10:00") == ERR("nothing_to_undo")
    assert g.player("Ann")["pts"] == 2
    assert g.state()["period"] == 2


def test_U1_repeated_undo():
    g = new()
    g.call("Ann two", "9:00")
    g.call("Bo two", "8:00")
    assert g.call("undo", "8:00") == OK("Bo", "undo")
    assert g.call("undo", "8:00") == OK("Ann", "undo")
    assert g.call("undo", "8:00") == ERR("nothing_to_undo")
    assert g.team_score("Home") == 0


def test_U1_undo_clock_checked():
    g = new()
    g.call("Ann two", "5:00")
    assert g.call("undo", "6:00") == ERR("bad_clock")
    assert g.player("Ann")["pts"] == 2
    assert g.call("undo now", "5:00") == ERR("bad_call")
    assert g.player("Ann")["pts"] == 2


# ---------------------------------------------------------------- V (results, order)

@pytest.mark.parametrize("line", ["Ann dunk", "", "Ann two extra", "two Ann", "end periods",
                                  "undo now", "sub Ed Ann", "foul", "Ann miss", "Ann free"])
def test_V2_bad_call(line):
    g = new()
    assert g.call(line, "9:00") == ERR("bad_call")


def test_V2_check_order():
    g = new()
    assert g.call("Ann dunk", "xx") == ERR("bad_call")
    assert g.call("Zed two", "xx") == ERR("bad_clock")
    assert g.call("Flo two", "xx") == ERR("bad_clock")
    assert g.call("an two", "99:99") == ERR("bad_clock")


def test_V1_end_period_result_shape():
    g = new()
    r = g.call("end period", "0:00")
    assert r == {"ok": True, "player": None, "event": "end_period", "game_over": False}


# ---------------------------------------------------------------- Q (queries)

def test_Q1_player_keys_and_errors():
    g = new()
    p = g.player("Ann")
    assert set(p.keys()) == set(COUNTERS) | {"sec", "on_court", "fouled_out"}
    assert p["on_court"] is True and p["fouled_out"] is False
    assert g.player("anni")["on_court"] is True
    with pytest.raises(KeyError):
        g.player("zzz")
    with pytest.raises(KeyError):
        g.player("an")


def test_Q2_team_score():
    g = new()
    g.call("Ann three", "9:00")
    g.call("Bo ft", "9:00")
    g.call("Gus two", "9:00")
    assert g.team_score("Home") == 4
    assert g.team_score("home") == 4
    assert g.team_score("Away") == 2
    with pytest.raises(KeyError):
        g.team_score("Nope")


def test_Q3_fresh_state():
    g = new()
    assert g.state() == {
        "period": 1, "clock": "10:00", "game_over": False,
        "team_fouls": {"Home": 0, "Away": 0},
        "timeouts_left": {"Home": 4, "Away": 4},
        "on_court": {"Home": HOME_START, "Away": AWAY_START},
    }


def test_Q3_state_after_calls():
    g = new()
    g.call("foul Gus", "7:05")
    g.call("timeout Home", "7:05")
    g.call("sub Lu for Gus", "6:59")
    assert g.state() == {
        "period": 1, "clock": "6:59", "game_over": False,
        "team_fouls": {"Home": 0, "Away": 1},
        "timeouts_left": {"Home": 3, "Away": 4},
        "on_court": {"Home": HOME_START, "Away": ["Hal", "Ivy", "Jo", "Kat", "Lu"]},
    }


# ---------------------------------------------------------------- P (report)

def test_P_full_report():
    g = Game({"Home": ["Ann", "Bo"], "Away": ["Cy"]})
    g.call("ann three", "9:00")
    g.call("foul cy", "8:00")
    g.call("bo miss ft", "7:30")
    expected = "\n".join([
        "Home 3 - 0 Away  Q1 7:30",
        "Home",
        "NAME         MIN PTS    FG    3P    FT REB AST PF",
        "Ann         2:30   3   1-1   1-1   0-0   0   0  0",
        "Bo          2:30   0   0-0   0-0   0-1   0   0  0",
        "TOTAL              3   1-1   1-1   0-1   0   0  0",
        "",
        "Away",
        "NAME         MIN PTS    FG    3P    FT REB AST PF",
        "Cy          2:30   0   0-0   0-0   0-0   0   0  1",
        "TOTAL              0   0-0   0-0   0-0   0   0  1",
    ])
    assert g.report() == expected


def test_P1_header_regulation_period_label():
    g = new()
    g.call("Gus three", "2:13")
    assert g.report().split("\n")[0] == "Home 0 - 3 Away  Q1 2:13"
    g.call("end period", "0:00")
    assert g.report().split("\n")[0] == "Home 0 - 3 Away  Q2 10:00"


def test_P2_sorting():
    g = Game({"Home": ["Ann", "Bo"], "Away": ["Cy"]})
    g.call("bo two", "9:00")
    lines = g.report().split("\n")
    assert lines[3] == row("Bo", "1:00", 2, "1-1", "0-0", "0-0", 0, 0, 0)
    assert lines[4] == row("Ann", "1:00", 0, "0-0", "0-0", "0-0", 0, 0, 0)
    g.call("ann two", "8:00")
    lines = g.report().split("\n")
    assert lines[3] == row("Ann", "2:00", 2, "1-1", "0-0", "0-0", 0, 0, 0)
    assert lines[4] == row("Bo", "2:00", 2, "1-1", "0-0", "0-0", 0, 0, 0)


def test_P2_no_rows_when_nobody_played():
    g = Game({"Home": ["Ann", "Bo"], "Away": ["Cy"]})
    g.call("timeout Home", "10:00")
    assert g.report() == "\n".join([
        "Home 0 - 0 Away  Q1 10:00",
        "Home",
        HEADER,
        "TOTAL              0   0-0   0-0   0-0   0   0  0",
        "",
        "Away",
        HEADER,
        "TOTAL              0   0-0   0-0   0-0   0   0  0",
    ])


def test_P2_row_with_stat_but_no_seconds():
    g = Game({"Home": ["Ann", "Bo"], "Away": ["Cy"]})
    g.call("ann two", "10:00")
    lines = g.report().split("\n")
    assert lines[:5] == [
        "Home 2 - 0 Away  Q1 10:00",
        "Home",
        HEADER,
        row("Ann", "0:00", 2, "1-1", "0-0", "0-0", 0, 0, 0),
        "TOTAL              2   1-1   0-0   0-0   0   0  0",
    ]


def test_P2_bench_players_not_listed():
    g = new()
    g.call("Ann two", "9:00")
    lines = g.report().split("\n")
    names = [ln.split()[0] for ln in lines[3:9]]
    assert names == ["Ann", "Annika", "Bo", "Cy", "Di", "TOTAL"]
    assert not any(ln.startswith("Ed ") or ln.startswith("Flo") for ln in lines)


def test_P3_header_and_row_format():
    g = new()
    g.call("Ann two", "9:00")
    g.call("Ann board", "9:00")
    g.call("Ann assist", "9:00")
    g.call("end period", "0:00")
    lines = g.report().split("\n")
    assert lines[2] == HEADER
    assert lines[3] == "Ann        10:00   2   1-1   0-0   0-0   1   1  0"


def test_P3_fouled_out_names():
    g = Game({"Home": ["Christopher", "Bo"], "Away": ["Cy"]})
    for _ in range(4):
        g.call("foul chris", "9:30")
    g.call("foul chris", "9:00")
    assert "Christoph*  1:00   0   0-0   0-0   0-0   0   0  5" in g.report().split("\n")

    g2 = new()
    for c in ["9:00", "8:00", "7:00", "6:00", "5:00"]:
        g2.call("foul Ann", c)
    assert "Ann*        5:00   0   0-0   0-0   0-0   0   0  5" in g2.report().split("\n")


def test_P3_total_sums_team():
    g = Game({"Home": ["Ann", "Bo"], "Away": ["Cy"]})
    g.call("ann three", "9:00")
    g.call("bo miss three", "9:00")
    g.call("bo ft", "9:00")
    g.call("bo board", "9:00")
    g.call("foul ann", "9:00")
    g.call("foul bo", "9:00")
    lines = g.report().split("\n")
    assert lines[5] == "TOTAL              4   1-2   1-2   1-1   1   0  2"


def test_P_final_no_overtime():
    g = Game({"Home": ["Ann", "Bo"], "Away": ["Cy"]}, periods=1)
    g.call("ann two", "9:00")
    g.call("end period", "0:00")
    rep = g.report()
    assert rep.split("\n")[0] == "Home 2 - 0 Away  FINAL"
    assert not rep.endswith("\n")
