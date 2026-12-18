from courtside_game import Game

R = {"Home": ["Alice","Bob","Carl","Dan","Eve","Frank"], "Away": ["Gina","Hank","Ivan","Jack","Kim","Leo"]}

def test_basic_and_minutes():
    g = Game(R, periods=1, period_len=600)
    assert g.call("ALICE  two", "9:50") == {"ok": True, "player": "Alice", "event": "2pm"}
    assert g.call("al 3", "9:40")["event"] == "3pm"
    assert g.call("a 3", "9:40") == {"ok": False, "error": "unknown_player"}
    assert g.call("frank two", "9:40") == {"ok": False, "error": "not_on_court"}
    assert g.call("bob two", "9:41") == {"ok": False, "error": "bad_clock"}
    assert g.call("bob two", "09:30") == {"ok": False, "error": "bad_clock"}
    assert g.call("bob two", "10:01") == {"ok": False, "error": "bad_clock"}
    assert g.call("bob dunk", "99") == {"ok": False, "error": "bad_call"}
    assert g.call("sub frank for alice", "5:00")["player"] == "Frank"
    g.call("frank two", "3:00")
    assert g.player("alice")["sec"] == 300
    assert g.player("frank")["sec"] == 120
    r = g.call("undo", "3:00"); assert r["player"] == "Frank"
    r = g.call("undo", "3:00"); assert r == {"ok": True, "player": "Frank", "event": "undo"}
    assert g.player("alice")["sec"] == 420 and g.player("frank")["sec"] == 0
    assert g.state()["clock"] == "3:00"
    assert g.call("bob two", "3:01")["error"] == "bad_clock"

def test_fouls_bonus_foulout():
    g = Game(R)
    for i in range(4):
        r = g.call("foul alice", "9:00"); assert r["bonus"] is False
    r = g.call("foul alice", "8:00"); assert r["bonus"] is True
    assert g.player("alice")["fouled_out"] and not g.player("alice")["on_court"]
    assert g.call("alice two", "8:00")["error"] == "fouled_out"
    assert g.call("sub alice for bob", "8:00")["error"] == "fouled_out"
    assert g.call("sub gina for bob", "8:00")["error"] == "bad_call"
    g.call("undo", "7:00")
    assert g.player("alice")["on_court"] and g.player("alice")["sec"] == 180
    assert g.state()["team_fouls"]["Home"] == 4

def test_timeouts_and_end():
    g = Game(R, periods=1, timeouts=1)
    assert g.call("timeout home", "5:00") == {"ok": True, "player": None, "event": "timeout", "team": "Home", "left": 0}
    assert g.call("timeout home", "5:00")["error"] == "no_timeouts"
    assert g.call("timeout nobody", "x")["error"] == "bad_call"
    assert g.call("end period", "0:01")["error"] == "bad_clock"
    r = g.call("end period", "0:00"); assert r["game_over"] is False
    s = g.state(); assert s["period"] == 2 and s["clock"] == "5:00"
    assert g.call("undo", "4:00")["error"] == "nothing_to_undo"
    assert g.state()["clock"] == "5:00"
    g.call("kim ft", "1:00")
    assert g.call("end period", "0:00")["game_over"] is True
    assert g.call("undo", "0:00")["error"] == "game_over"
    rep = g.report()
    print(rep)
    assert rep.splitlines()[0] == "Home 0 - 1 Away  FINAL (OT)"
    assert rep.splitlines()[2] == "NAME         MIN PTS    FG    3P    FT REB AST PF"
    assert g.player("kim")["sec"] == 900
