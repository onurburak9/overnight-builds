"""Hidden acceptance suite for M1 (courtside_game). Test names start with the spec clause id."""
# Tag C0 = the stat-call table of spec section C (it has no clause id of its own).
import pytest
from courtside_game import Game

ROSTER = {"Home": ["Kai", "Maya", "Jo", "Jordan", "Ana", "Bea", "Cy"],
          "Away": ["Sam", "Lee", "Max", "Ty", "Uma", "Vic"]}


def new(**kw):
    return Game({k: list(v) for k, v in ROSTER.items()}, **kw)


@pytest.fixture
def g():
    return new()


def small():
    return new(periods=2, period_len=120, ot_len=60)


# ---------------- clock ----------------
@pytest.mark.parametrize("clock", ["10:01", "9:60", "abc", "9-58", "", "-1:00", "09:5", "1:5"])
def test_K1_bad_clock_formats(g, clock):
    assert g.call("Kai two", clock) == {"ok": False, "error": "bad_clock"}
    assert g.player("Kai")["pts"] == 0


@pytest.mark.parametrize("clock", ["10:00", "9:58", "0:07", "0:00"])
def test_K1_good_clock_formats(g, clock):
    assert g.call("Kai two", clock)["ok"] is True


def test_K1_ot_length_limit():
    g = small()
    g.call("end period", "0:00")
    g.call("end period", "0:00")  # 0-0 tie -> OT of 60 s
    assert g.state()["period"] == 3
    assert g.call("Kai two", "1:01") == {"ok": False, "error": "bad_clock"}
    assert g.call("Kai two", "1:00")["ok"]


def test_K2_clock_cannot_go_up(g):
    g.call("Kai two", "8:00")
    assert g.call("Kai two", "8:01") == {"ok": False, "error": "bad_clock"}
    assert g.call("Kai two", "8:00")["ok"]
    assert g.player("Kai")["pts"] == 4


def test_K2_first_call_of_period_any_clock():
    g = small()
    g.call("Kai two", "0:10")
    g.call("end period", "0:00")
    assert g.call("Kai two", "2:00")["ok"]


def test_K3_end_period_needs_zero(g):
    assert g.call("end period", "0:01") == {"ok": False, "error": "bad_clock"}
    assert g.state()["period"] == 1
    r = g.call("end period", "0:00")
    assert r == {"ok": True, "player": None, "event": "end_period", "game_over": False}
    assert g.state()["period"] == 2 and g.state()["clock"] == "10:00"


def test_K3_regulation_win_ends_game():
    g = small()
    g.call("Kai two", "1:00")
    g.call("end period", "0:00")
    assert g.call("end period", "0:00")["game_over"] is True
    assert g.state()["game_over"] is True


def test_K3_tie_goes_to_overtime_repeatedly():
    g = small()
    g.call("end period", "0:00")
    assert g.call("end period", "0:00")["game_over"] is False
    assert g.state()["period"] == 3 and g.state()["clock"] == "1:00"
    assert g.call("end period", "0:00")["game_over"] is False
    assert g.state()["period"] == 4
    g.call("Sam ft", "0:30")
    assert g.call("end period", "0:00")["game_over"] is True


def test_K4_game_over_rejects_everything():
    g = small()
    g.call("Kai two", "1:00")
    g.call("end period", "0:00")
    g.call("end period", "0:00")
    for line in ["Kai two", "undo", "end period", "timeout Home", "nonsense words"]:
        assert g.call(line, "0:00") == {"ok": False, "error": "game_over"}


def test_K5_rejected_call_keeps_clock(g):
    g.call("Kai two", "8:00")
    assert g.call("Zed two", "7:00")["ok"] is False
    assert g.state()["clock"] == "8:00"
    assert g.call("Kai two", "7:30")["ok"]


# ---------------- stat calls ----------------
@pytest.mark.parametrize("line,key,val", [("Kai two", "pts", 2), ("Kai 3", "3pm", 1), ("Kai miss 2", "fga", 1),
                                          ("Kai miss three", "3pa", 1), ("Kai free throw", "ftm", 1),
                                          ("Kai miss ft", "fta", 1), ("Kai rebound", "reb", 1),
                                          ("Kai assist", "ast", 1), ("Kai steal", "stl", 1),
                                          ("Kai turnover", "tov", 1), ("foul Kai", "pf", 1)])
def test_C0_stat_table(g, line, key, val):
    assert g.call(line, "9:00")["ok"]
    assert g.player("Kai")[key] == val


def test_C0_events(g):
    assert g.call("kai three", "9:00") == {"ok": True, "player": "Kai", "event": "3pm"}
    assert g.call("Kai miss free throw", "9:00")["event"] == "fta"


def test_C0_prefix_and_ambiguity(g):
    assert g.call("may two", "9:00")["player"] == "Maya"
    assert g.call("ma two", "9:00") == {"ok": False, "error": "ambiguous_player"}
    assert g.call("jo two", "9:00")["player"] == "Jo"
    assert g.call("k two", "9:00") == {"ok": False, "error": "unknown_player"}
    assert g.call("zed two", "9:00") == {"ok": False, "error": "unknown_player"}


def test_C1_bench_and_fouled_out(g):
    assert g.call("Bea two", "9:00") == {"ok": False, "error": "not_on_court"}
    for _ in range(5):
        g.call("foul Kai", "9:00")
    assert g.call("Kai two", "9:00") == {"ok": False, "error": "fouled_out"}


# ---------------- subs and minutes ----------------
def test_S1_starters(g):
    assert g.state()["on_court"] == {"Home": ["Kai", "Maya", "Jo", "Jordan", "Ana"],
                                     "Away": ["Sam", "Lee", "Max", "Ty", "Uma"]}


def test_S2_sub_and_order(g):
    assert g.call("sub Bea for Kai", "9:00") == {"ok": True, "player": "Bea", "event": "sub"}
    assert g.state()["on_court"]["Home"] == ["Maya", "Jo", "Jordan", "Ana", "Bea"]


def test_S2_sub_errors(g):
    assert g.call("sub Bea for Sam", "9:00") == {"ok": False, "error": "bad_call"}
    assert g.call("sub Maya for Kai", "9:00") == {"ok": False, "error": "not_on_court"}
    assert g.call("sub Bea for Cy", "9:00") == {"ok": False, "error": "not_on_court"}
    assert g.call("sub Zed for Kai", "9:00") == {"ok": False, "error": "unknown_player"}
    assert g.call("sub Bea Kai", "9:00") == {"ok": False, "error": "bad_call"}


def test_S2_fouled_out_in_checked_before_team(g):
    for _ in range(5):
        g.call("foul Kai", "9:00")
    assert g.call("sub Kai for Sam", "9:00") == {"ok": False, "error": "fouled_out"}


def test_S3_minutes_simple(g):
    g.call("sub Bea for Kai", "7:30")
    g.call("Maya two", "5:00")
    assert g.player("Kai")["sec"] == 150
    assert g.player("Bea")["sec"] == 150
    assert g.player("Maya")["sec"] == 300
    assert g.player("Cy")["sec"] == 0


def test_S3_minutes_across_periods():
    g = small()
    g.call("sub Bea for Kai", "1:00")
    g.call("end period", "0:00")
    g.call("Maya two", "1:30")
    assert g.player("Kai")["sec"] == 60
    assert g.player("Bea")["sec"] == 60 + 30
    assert g.player("Maya")["sec"] == 150
    g.call("end period", "0:00")
    assert g.player("Maya")["sec"] == 240


def test_S3_minutes_only_up_to_last_clock(g):
    assert g.player("Kai")["sec"] == 0
    g.call("Kai two", "9:15")
    assert g.player("Kai")["sec"] == 45
    assert g.player("Sam")["sec"] == 45
    g.call("Kai board", "9:15")
    assert g.player("Kai")["sec"] == 45


def test_S3_sub_back_in(g):
    g.call("sub Bea for Kai", "9:00")
    g.call("sub Kai for Bea", "8:00")
    g.call("Kai two", "7:00")
    assert g.player("Kai")["sec"] == 120 and g.player("Bea")["sec"] == 60


# ---------------- fouls ----------------
def test_F1_team_fouls_and_reset():
    g = small()
    g.call("foul Kai", "1:50")
    g.call("foul Maya", "1:40")
    g.call("foul Sam", "1:40")
    assert g.state()["team_fouls"] == {"Home": 2, "Away": 1}
    g.call("end period", "0:00")
    assert g.state()["team_fouls"] == {"Home": 0, "Away": 0}
    assert g.player("Kai")["pf"] == 1


def test_F2_bonus_flag(g):
    rs = [g.call(f"foul {n}", "9:00") for n in ["Kai", "Maya", "Jo", "Jordan", "Ana", "Kai"]]
    assert [r["bonus"] for r in rs] == [False, False, False, False, True, True]
    assert rs[0] == {"ok": True, "player": "Kai", "event": "pf", "bonus": False}


def test_F2_bonus_resets_next_period():
    g = small()
    for n in ["Kai", "Maya", "Jo", "Jordan", "Ana"]:
        g.call(f"foul {n}", "1:00")
    g.call("end period", "0:00")
    assert g.call("foul Kai", "1:00")["bonus"] is False


def test_F2_only_pf_has_bonus(g):
    assert "bonus" not in g.call("Kai two", "9:00")


def test_F3_foul_out_stops_minutes(g):
    for _ in range(4):
        g.call("foul Kai", "9:00")
    g.call("foul Kai", "8:00")
    assert g.player("Kai")["fouled_out"] is True and g.player("Kai")["on_court"] is False
    g.call("Maya two", "6:00")
    assert g.player("Kai")["sec"] == 120
    assert g.state()["on_court"]["Home"] == ["Maya", "Jo", "Jordan", "Ana"]
    assert g.call("sub Bea for Maya", "6:00")["ok"]


# ---------------- timeouts ----------------
def test_T1_timeouts(g):
    assert g.call("timeout home", "9:00") == {"ok": True, "player": None, "event": "timeout", "team": "Home", "left": 3}
    for _ in range(3):
        g.call("timeout Home", "9:00")
    assert g.call("timeout Home", "9:00") == {"ok": False, "error": "no_timeouts"}
    assert g.state()["timeouts_left"] == {"Home": 0, "Away": 4}


def test_T1_timeouts_last_whole_game():
    g = small()
    g.call("timeout Away", "1:00")
    g.call("end period", "0:00")
    assert g.state()["timeouts_left"]["Away"] == 3


def test_T1_unknown_team(g):
    assert g.call("timeout Lakers", "9:00") == {"ok": False, "error": "bad_call"}


def test_T1_custom_count():
    g = new(timeouts=1)
    g.call("timeout Away", "9:00")
    assert g.call("timeout away", "9:00") == {"ok": False, "error": "no_timeouts"}


# ---------------- undo ----------------
def test_U1_undo_stat(g):
    g.call("Kai three", "9:00")
    assert g.call("undo", "8:50") == {"ok": True, "player": "Kai", "event": "undo"}
    assert g.player("Kai")["pts"] == 0
    assert g.state()["clock"] == "8:50"


def test_U1_undo_nothing(g):
    assert g.call("undo", "9:00") == {"ok": False, "error": "nothing_to_undo"}
    assert g.state()["clock"] == "10:00"


def test_U1_undo_does_not_cross_period():
    g = small()
    g.call("Kai two", "1:00")
    g.call("end period", "0:00")
    assert g.call("undo", "1:00") == {"ok": False, "error": "nothing_to_undo"}
    assert g.team_score("Home") == 2


def test_U1_undo_sub_moves_minutes_back(g):
    g.call("sub Bea for Kai", "5:00")
    g.call("Maya two", "3:00")
    assert g.call("undo", "3:00")["player"] == "Maya"
    assert g.call("undo", "3:00")["player"] == "Bea"
    assert g.player("Kai")["sec"] == 420 and g.player("Bea")["sec"] == 0
    assert g.player("Kai")["on_court"] and not g.player("Bea")["on_court"]


def test_U1_undo_foul_out(g):
    for _ in range(4):
        g.call("foul Kai", "9:00")
    g.call("foul Kai", "8:00")
    g.call("undo", "7:00")
    assert g.player("Kai")["fouled_out"] is False and g.player("Kai")["on_court"] is True
    assert g.player("Kai")["sec"] == 180
    assert g.state()["team_fouls"]["Home"] == 4


def test_U1_undo_timeout(g):
    g.call("timeout Away", "9:00")
    assert g.call("undo", "9:00") == {"ok": True, "player": None, "event": "undo"}
    assert g.state()["timeouts_left"]["Away"] == 4


def test_U1_undo_clock_checked(g):
    g.call("Kai two", "8:00")
    assert g.call("undo", "8:30") == {"ok": False, "error": "bad_clock"}
    assert g.player("Kai")["pts"] == 2


def test_U1_undo_is_not_undoable(g):
    g.call("Kai two", "9:00")
    g.call("Kai three", "9:00")
    g.call("undo", "9:00")
    g.call("undo", "9:00")
    assert g.team_score("Home") == 0
    assert g.call("undo", "9:00")["ok"] is False


# ---------------- results and order of checks ----------------
@pytest.mark.parametrize("line", ["", "Kai", "Kai dunk", "end", "end game", "sub Bea for", "timeout",
                                  "timeout Home now", "foul", "undo please", "Kai dime", "Kai block"])
def test_V2_bad_call(g, line):
    assert g.call(line, "9:00") == {"ok": False, "error": "bad_call"}


def test_V2_bad_call_before_bad_clock(g):
    assert g.call("Kai dunk", "99:99") == {"ok": False, "error": "bad_call"}


def test_V2_bad_clock_before_names(g):
    assert g.call("Zed two", "99:99") == {"ok": False, "error": "bad_clock"}
    assert g.call("Bea two", "11:00") == {"ok": False, "error": "bad_clock"}


def test_R2_case_and_spaces(g):
    assert g.call("  KAI   Miss  Three ", " 9:00 ".strip())["event"] == "3pa"
    assert g.team_score("  home ".strip()) == 0


# ---------------- queries ----------------
def test_Q1_keys(g):
    assert set(g.player("Kai")) == {"pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta", "reb", "ast", "stl",
                                    "tov", "pf", "sec", "on_court", "fouled_out"}
    with pytest.raises(KeyError):
        g.player("Zed")
    with pytest.raises(KeyError):
        g.player("ma")


def test_Q2_team_score(g):
    g.call("Kai three", "9:00")
    g.call("Sam ft", "9:00")
    assert (g.team_score("home"), g.team_score("AWAY")) == (3, 1)
    with pytest.raises(KeyError):
        g.team_score("Lakers")


def test_Q3_state_initial(g):
    assert g.state() == {"period": 1, "clock": "10:00", "game_over": False,
                         "team_fouls": {"Home": 0, "Away": 0}, "timeouts_left": {"Home": 4, "Away": 4},
                         "on_court": {"Home": ["Kai", "Maya", "Jo", "Jordan", "Ana"],
                                      "Away": ["Sam", "Lee", "Max", "Ty", "Uma"]}}


def test_Q3_clock_format(g):
    g.call("Kai two", "0:07")
    assert g.state()["clock"] == "0:07"


# ---------------- report ----------------
HEADER = "NAME         MIN PTS    FG    3P    FT REB AST PF"


def test_P1_header_regulation(g):
    g.call("Kai three", "2:13")
    assert g.report().split("\n")[0] == "Home 3 - 0 Away  Q1 2:13"


def test_P1_header_ot_and_final():
    g = small()
    g.call("end period", "0:00")
    g.call("end period", "0:00")
    assert g.report().split("\n")[0] == "Home 0 - 0 Away  OT1 1:00"
    g.call("Lee two", "0:20")
    assert g.report().split("\n")[0] == "Home 0 - 2 Away  OT1 0:20"
    g.call("end period", "0:00")
    assert g.report().split("\n")[0] == "Home 0 - 2 Away  FINAL (OT)"


def test_P1_final_regulation():
    g = small()
    g.call("Kai two", "1:00")
    g.call("end period", "0:00")
    g.call("end period", "0:00")
    assert g.report().split("\n")[0] == "Home 2 - 0 Away  FINAL"


def test_P2_P3_full_report():
    g = Game({"Home": ["Kai", "Maximilian", "Jo"], "Away": ["Sam", "Lee"]}, periods=1, period_len=120)
    g.call("Jo three", "1:40")
    g.call("Kai two", "1:30")
    g.call("Kai miss three", "1:30")
    g.call("Kai ft", "1:20")
    g.call("Kai miss ft", "1:20")
    for _ in range(5):
        g.call("foul Maximilian", "1:00")
    g.call("Sam board", "0:45")
    g.call("Lee assist", "0:45")
    g.call("Lee two", "0:30")
    expected = "\n".join([
        "Home 6 - 2 Away  Q1 0:30",
        "Home",
        HEADER,
        "Kai         1:30   3   1-2   0-1   1-2   0   0  0",
        "Jo          1:30   3   1-1   1-1   0-0   0   0  0",
        "Maximilia*  1:00   0   0-0   0-0   0-0   0   0  5",
        "TOTAL              6   2-3   1-2   1-2   0   0  5",
        "",
        "Away",
        HEADER,
        "Lee         1:30   2   1-1   0-0   0-0   0   1  0",
        "Sam         1:30   0   0-0   0-0   0-0   1   0  0",
        "TOTAL              2   1-1   0-0   0-0   1   1  0",
    ])
    assert g.report() == expected


def test_P2_unused_players_left_out(g):
    rep = g.report().split("\n")
    assert rep[1:4] == ["Home", HEADER, "TOTAL              0   0-0   0-0   0-0   0   0  0"]
    assert not any(l.startswith("Bea") for l in rep)


def test_P2_bench_player_who_played_listed(g):
    g.call("sub Bea for Kai", "9:00")
    g.call("Maya two", "8:00")
    lines = g.report().split("\n")
    assert "Bea         1:00   0   0-0   0-0   0-0   0   0  0" in lines
    assert "Kai         1:00   0   0-0   0-0   0-0   0   0  0" in lines


def test_P2_sort_points_then_roster(g):
    g.call("Ana two", "9:00")
    g.call("Jo two", "9:00")
    g.call("Maya three", "9:00")
    names = [l.split()[0] for l in g.report().split("\n")[3:9]]
    assert names == ["Maya", "Jo", "Ana", "Kai", "Jordan", "TOTAL"]


def test_P3_no_trailing_newline(g):
    assert not g.report().endswith("\n")
    assert g.report().count("\n\n") == 1


def test_R1_small_roster():
    g = Game({"A": ["X1", "Y2"], "B": ["Z3"]})
    assert g.state()["on_court"] == {"A": ["X1", "Y2"], "B": ["Z3"]}
    g.call("x1 two", "9:00")
    assert g.player("x1")["sec"] == 60
