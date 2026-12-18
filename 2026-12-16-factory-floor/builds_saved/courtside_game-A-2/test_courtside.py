from courtside_game import Game

R = {"Home": ["Alan", "Al", "Bob", "Carl", "Dave", "Ed", "Frank"],
     "Away": ["Gus", "Hal", "Ian", "Jon", "Ken", "Lou"]}

def test_basic_and_names():
    g = Game(R)
    assert g.call("al two", "9:50") == {"ok": True, "player": "Al", "event": "2pm"}
    assert g.call("ala  3", "9:40")["player"] == "Alan"
    assert g.call("a two", "9:40") == {"ok": False, "error": "unknown_player"}
    assert g.call("ed two", "9:40") == {"ok": False, "error": "not_on_court"}
    assert g.call("zz two", "9:41") == {"ok": False, "error": "bad_clock"}
    assert g.call("zz dunk", "9:41") == {"ok": False, "error": "bad_call"}
    assert g.call("bob two", "09:00")["error"] == "bad_clock"
    assert g.call("bob two", "10:01")["error"] == "bad_clock"
    assert g.team_score("home") == 5
    assert g.player("Al")["sec"] == 20

def test_sub_undo_minutes():
    g = Game(R)
    g.call("sub ed for bob", "5:00")
    g.call("alan two", "3:00")
    g.call("undo", "3:00")
    r = g.call("undo", "3:00")
    assert r == {"ok": True, "player": "Ed", "event": "undo"}
    assert g.player("bob")["sec"] == 420 and g.player("ed")["sec"] == 0
    assert g.call("undo", "2:00")["error"] == "nothing_to_undo"
    assert g.state()["clock"] == "3:00"

def test_fouls_bonus_foulout_ot():
    g = Game(R, periods=1, period_len=60, ot_len=30, timeouts=1)
    for i in range(4):
        assert g.call("foul gus", "0:50")["bonus"] is False
    r = g.call("foul gus", "0:40")
    assert r["bonus"] is True and g.player("gus")["fouled_out"]
    assert g.call("gus two", "0:40")["error"] == "fouled_out"
    assert g.call("sub gus for lou", "0:40")["error"] == "fouled_out"
    assert g.call("timeout away", "0:30")["left"] == 0
    assert g.call("timeout away", "0:30")["error"] == "no_timeouts"
    assert g.call("timeout nobody", "0:30")["error"] == "bad_call"
    assert g.call("end period", "0:01")["error"] == "bad_clock"
    assert g.call("end period", "0:00")["game_over"] is False
    st = g.state()
    assert st["period"] == 2 and st["clock"] == "0:30" and st["team_fouls"]["Away"] == 0
    assert g.player("gus")["sec"] == 20
    g.call("bob two", "0:10")
    assert g.call("end period", "0:00")["game_over"] is True
    assert g.call("undo", "0:00")["error"] == "game_over"
    rep = g.report()
    print(rep)
    assert rep.splitlines()[0] == "Home 2 - 0 Away  FINAL (OT)"
    assert "NAME         MIN PTS    FG    3P    FT REB AST PF" in rep
    assert "Gus*" in rep and not rep.endswith("\n")

def test_undo_foulout():
    g = Game(R)
    for _ in range(5):
        g.call("foul hal", "8:00")
    g.call("undo", "6:00")
    p = g.player("hal")
    assert p["on_court"] and not p["fouled_out"] and p["pf"] == 4 and p["sec"] == 240
