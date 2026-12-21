"""courtside_box: turn spoken basketball stat calls into a box score (Spec T1)."""

import copy

STAT_KEYS = ("pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta",
             "reb", "ast", "stl", "blk", "tov", "pf")

# event -> stat increments
EVENT_DELTAS = {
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

# call words following "<name>" -> event
STAT_PHRASES = {
    ("two",): "2pm", ("2",): "2pm",
    ("three",): "3pm", ("3",): "3pm",
    ("miss", "two"): "2pa", ("miss", "2"): "2pa",
    ("miss", "three"): "3pa", ("miss", "3"): "3pa",
    ("free", "throw"): "ftm", ("ft",): "ftm",
    ("miss", "free", "throw"): "fta", ("miss", "ft"): "fta",
    ("board",): "reb", ("rebound",): "reb",
    ("assist",): "ast", ("dime",): "ast",
    ("steal",): "stl",
    ("block",): "blk",
    ("turnover",): "tov", ("to",): "tov",
    ("foul",): "pf",
    ("and", "one"): "and1", ("and", "1"): "and1",
}

FOUL_LIMIT = 5


class _NameError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class BoxScore:
    def __init__(self, roster):
        self._team_of = {}        # player -> team
        self._players = []        # roster order
        self._teams = {}          # lower team name -> team name
        self._team_players = {}   # team -> list of players
        for team, names in roster.items():
            self._teams[" ".join(team.split()).lower()] = team
            self._team_players[team] = list(names)
            for name in names:
                self._team_of[name] = team
                self._players.append(name)
        self._stats = {p: {k: 0 for k in STAT_KEYS} for p in self._players}
        self._on_court = set()
        for team, names in roster.items():
            self._on_court.update(list(names)[:5])
        self._fouled_out = set()
        self._history = []  # (player, snapshot) for each accepted, undoable call

    # ---------- name resolution ----------
    def _resolve(self, token):
        t = token.lower()
        exact = [p for p in self._players if p.lower() == t]
        if exact:
            return exact[0]
        if len(t) < 2:
            raise _NameError("unknown_player")
        matches = [p for p in self._players if p.lower().startswith(t)]
        if not matches:
            raise _NameError("unknown_player")
        if len(matches) > 1:
            raise _NameError("ambiguous_player")
        return matches[0]

    # ---------- state ----------
    def _snapshot(self):
        return (copy.deepcopy(self._stats), set(self._on_court), set(self._fouled_out))

    def _restore(self, snap):
        self._stats, self._on_court, self._fouled_out = snap

    @staticmethod
    def _err(code):
        return {"ok": False, "error": code}

    # ---------- calls ----------
    def call(self, line):
        if not isinstance(line, str):
            return self._err("bad_call")
        tokens = line.lower().split()
        if not tokens:
            return self._err("bad_call")

        if tokens == ["undo"]:
            if not self._history:
                return self._err("nothing_to_undo")
            player, snap = self._history.pop()
            self._restore(snap)
            return {"ok": True, "player": player, "event": "undo"}

        # sub <in> for <out>
        if len(tokens) == 4 and tokens[0] == "sub" and tokens[2] == "for":
            return self._sub(tokens[1], tokens[3])

        # <name> <stat words>
        event = STAT_PHRASES.get(tuple(tokens[1:]))
        name_tok = tokens[0]
        if event is None and len(tokens) == 2 and tokens[0] == "foul":
            event, name_tok = "pf", tokens[1]
        if event is None:
            return self._err("bad_call")
        return self._stat(name_tok, event)

    def _stat(self, name_tok, event):
        try:
            player = self._resolve(name_tok)
        except _NameError as e:
            return self._err(e.code)
        if player in self._fouled_out:
            return self._err("fouled_out")
        if player not in self._on_court:
            return self._err("not_on_court")
        snap = self._snapshot()
        stats = self._stats[player]
        for k, v in EVENT_DELTAS[event].items():
            stats[k] += v
        if event == "pf" and stats["pf"] >= FOUL_LIMIT:
            self._fouled_out.add(player)
            self._on_court.discard(player)
        self._history.append((player, snap))
        return {"ok": True, "player": player, "event": event}

    def _sub(self, in_tok, out_tok):
        try:
            p_in = self._resolve(in_tok)
            p_out = self._resolve(out_tok)
        except _NameError as e:
            return self._err(e.code)
        if p_in in self._fouled_out:
            return self._err("fouled_out")
        if self._team_of[p_in] != self._team_of[p_out]:
            return self._err("bad_call")
        if p_out not in self._on_court or p_in in self._on_court:
            return self._err("not_on_court")
        snap = self._snapshot()
        self._on_court.discard(p_out)
        self._on_court.add(p_in)
        self._history.append((p_in, snap))
        return {"ok": True, "player": p_in, "event": "sub"}

    # ---------- queries ----------
    def player(self, name):
        if not isinstance(name, str):
            raise KeyError(name)
        toks = name.split()
        if len(toks) != 1:
            raise KeyError(name)
        try:
            p = self._resolve(toks[0])
        except _NameError:
            raise KeyError(name)
        result = dict(self._stats[p])
        result["on_court"] = p in self._on_court
        return result

    def team_score(self, team):
        if not isinstance(team, str):
            raise KeyError(team)
        key = " ".join(team.split()).lower()
        if key not in self._teams:
            raise KeyError(team)
        real = self._teams[key]
        return sum(self._stats[p]["pts"] for p in self._team_players[real])
