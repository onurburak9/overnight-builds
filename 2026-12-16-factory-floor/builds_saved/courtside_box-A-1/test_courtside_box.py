import pytest
from courtside_box import BoxScore

R = {"Home": ["Kai", "Maya", "Jo", "Jordan", "Ann", "Bench1"], "Away": ["Sam", "Lee"]}

def b(): return BoxScore(R)

def test_basic_and_case():
    x = b()
    assert x.call("  KAI   two ") == {"ok": True, "player": "Kai", "event": "2pm"}
    assert x.call("ma 3")["event"] == "3pm"
    assert x.call("kai miss three")["event"] == "3pa"
    assert x.call("kai miss 2")["event"] == "2pa"
    assert x.call("kai Free  Throw")["event"] == "ftm"
    assert x.call("kai miss ft")["event"] == "fta"
    assert x.call("kai and one")["event"] == "and1"
    for c, e in [("board","reb"),("rebound","reb"),("assist","ast"),("dime","ast"),("steal","stl"),("block","blk"),("turnover","tov"),("to","tov"),("foul","pf")]:
        assert x.call("kai " + c)["event"] == e
    assert x.call("foul kai")["event"] == "pf"
    p = x.player("KAI")
    assert p == {"pts":6,"fgm":2,"fga":4,"3pm":0,"3pa":1,"ftm":2,"fta":3,"reb":2,"ast":2,"stl":1,"blk":1,"tov":2,"pf":2,"on_court":True}
    assert x.team_score("home") == 9 and x.team_score("AWAY") == 0
    with pytest.raises(KeyError): x.team_score("x")

def test_names():
    x = b()
    assert x.call("jo two")["player"] == "Jo"
    assert x.call("jor two")["player"] == "Jordan"
    assert x.call("j two") == {"ok": False, "error": "unknown_player"}
    assert x.call("zz two") == {"ok": False, "error": "unknown_player"}
    y = BoxScore({"A": ["Mark", "Mary"], "B": ["Z"]})
    assert y.call("mar two") == {"ok": False, "error": "ambiguous_player"}
    with pytest.raises(KeyError): y.player("mar")
    with pytest.raises(KeyError): y.player("q")
    assert x.call("") == {"ok": False, "error": "bad_call"}
    assert x.call("kai dunk") == {"ok": False, "error": "bad_call"}
    assert x.call("zz dunk") == {"ok": False, "error": "bad_call"}

def test_court_sub_undo():
    x = b()
    assert x.call("bench1 two") == {"ok": False, "error": "not_on_court"}
    assert x.call("sub bench1 for sam") == {"ok": False, "error": "bad_call"}
    assert x.call("sub kai for ann") == {"ok": False, "error": "not_on_court"}
    assert x.call("sub bench1 for ann") == {"ok": True, "player": "Bench1", "event": "sub"}
    assert not x.player("ann")["on_court"]
    assert x.call("undo") == {"ok": True, "player": "Bench1", "event": "undo"}
    assert x.player("ann")["on_court"] and not x.player("bench1")["on_court"]
    assert x.call("undo") == {"ok": False, "error": "nothing_to_undo"}

def test_foul_out():
    x = b()
    for _ in range(5): assert x.call("kai foul")["ok"]
    assert x.player("kai")["on_court"] is False
    assert x.call("kai two") == {"ok": False, "error": "fouled_out"}
    assert x.call("sub kai for maya") == {"ok": False, "error": "fouled_out"}
    assert x.call("sub bench1 for kai") == {"ok": False, "error": "not_on_court"}
    assert x.call("undo") == {"ok": True, "player": "Kai", "event": "undo"}
    assert x.player("kai")["on_court"] and x.player("kai")["pf"] == 4
    assert x.call("kai two")["ok"]
    for _ in range(5): x.call("undo")
    assert x.player("kai")["pf"] == 0
    assert x.call("undo")["error"] == "nothing_to_undo"
