"""Reference implementation for spec T1 (courtside_box). Hidden from builders."""

STAT_KEYS = ["pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta", "reb", "ast", "stl", "blk", "tov", "pf"]

DELTAS = {
    "2pm": {"pts": 2, "fgm": 1, "fga": 1},
    "3pm": {"pts": 3, "fgm": 1, "fga": 1, "3pm": 1, "3pa": 1},
    "2pa": {"fga": 1},
    "3pa": {"fga": 1, "3pa": 1},
    "ftm": {"pts": 1, "ftm": 1, "fta": 1},
    "fta": {"fta": 1},
    "reb": {"reb": 1},
    "ast": {"ast": 1},
    "stl": {"stl": 1},
    "blk": {"blk": 1},
    "tov": {"tov": 1},
    "pf": {"pf": 1},
    "and1": {"pts": 3, "fgm": 1, "fga": 1, "ftm": 1, "fta": 1},
}

SUFFIX = {
    ("two",): "2pm", ("2",): "2pm",
    ("three",): "3pm", ("3",): "3pm",
    ("miss", "two"): "2pa", ("miss", "2"): "2pa",
    ("miss", "three"): "3pa", ("miss", "3"): "3pa",
    ("free", "throw"): "ftm", ("ft",): "ftm",
    ("miss", "free", "throw"): "fta", ("miss", "ft"): "fta",
    ("board",): "reb", ("rebound",): "reb",
    ("assist",): "ast", ("dime",): "ast",
    ("steal",): "stl", ("block",): "blk",
    ("turnover",): "tov", ("to",): "tov",
    ("foul",): "pf",
    ("and", "one"): "and1", ("and", "1"): "and1",
}


class BoxScore:
    def __init__(self, roster):
        self.teams = {}
        self.team_of = {}
        self.names = []
        for team, players in roster.items():
            self.teams[team] = list(players)
            for p in players:
                self.team_of[p] = team
                self.names.append(p)
        self.stats = {p: {k: 0 for k in STAT_KEYS} for p in self.names}
        self.on = set()
        for team, players in self.teams.items():
            self.on.update(players[:5])
        self.out = set()
        self.history = []

    def _resolve(self, word):
        w = word.lower()
        for p in self.names:
            if p.lower() == w:
                return p, None
        if len(w) < 2:
            return None, "unknown_player"
        m = [p for p in self.names if p.lower().startswith(w)]
        if not m:
            return None, "unknown_player"
        if len(m) > 1:
            return None, "ambiguous_player"
        return m[0], None

    def call(self, line):
        words = line.lower().split()
        if not words:
            return {"ok": False, "error": "bad_call"}
        if words == ["undo"]:
            return self._undo()
        if words[0] == "sub":
            if len(words) == 4 and words[2] == "for":
                return self._sub(words[1], words[3])
            return {"ok": False, "error": "bad_call"}
        if words[0] == "foul" and len(words) == 2:
            name_word, event = words[1], "pf"
        else:
            event = SUFFIX.get(tuple(words[1:]))
            if event is None:
                return {"ok": False, "error": "bad_call"}
            name_word = words[0]
        p, err = self._resolve(name_word)
        if err:
            return {"ok": False, "error": err}
        if p in self.out:
            return {"ok": False, "error": "fouled_out"}
        if p not in self.on:
            return {"ok": False, "error": "not_on_court"}
        self._apply(p, event, 1)
        fouled = False
        if event == "pf" and self.stats[p]["pf"] >= 5:
            self.out.add(p)
            self.on.discard(p)
            fouled = True
        self.history.append(("stat", p, event, fouled))
        return {"ok": True, "player": p, "event": event}

    def _apply(self, p, event, sign):
        for k, v in DELTAS[event].items():
            self.stats[p][k] += sign * v

    def _sub(self, win, wout):
        pin, err = self._resolve(win)
        if err:
            return {"ok": False, "error": err}
        pout, err = self._resolve(wout)
        if err:
            return {"ok": False, "error": err}
        if self.team_of[pin] != self.team_of[pout]:
            return {"ok": False, "error": "bad_call"}
        if pin in self.out:
            return {"ok": False, "error": "fouled_out"}
        if pin in self.on or pout not in self.on:
            return {"ok": False, "error": "not_on_court"}
        self.on.discard(pout)
        self.on.add(pin)
        self.history.append(("sub", pin, pout))
        return {"ok": True, "player": pin, "event": "sub"}

    def _undo(self):
        if not self.history:
            return {"ok": False, "error": "nothing_to_undo"}
        h = self.history.pop()
        if h[0] == "sub":
            _, pin, pout = h
            self.on.discard(pin)
            self.on.add(pout)
            return {"ok": True, "player": pin, "event": "undo"}
        _, p, event, fouled = h
        self._apply(p, event, -1)
        if fouled:
            self.out.discard(p)
            self.on.add(p)
        return {"ok": True, "player": p, "event": "undo"}

    def player(self, name):
        p, err = self._resolve(name)
        if err:
            raise KeyError(name)
        d = dict(self.stats[p])
        d["on_court"] = p in self.on
        return d

    def team_score(self, team):
        for t, players in self.teams.items():
            if t.lower() == team.lower():
                return sum(self.stats[p]["pts"] for p in players)
        raise KeyError(team)
