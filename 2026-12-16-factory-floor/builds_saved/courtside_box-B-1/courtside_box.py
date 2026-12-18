"""courtside_box: turn spoken basketball stat calls into a box score (spec T1)."""

STAT_KEYS = ("pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta",
             "reb", "ast", "stl", "blk", "tov", "pf")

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

ONE_WORD = {
    "two": "2pm", "2": "2pm",
    "three": "3pm", "3": "3pm",
    "ft": "ftm",
    "board": "reb", "rebound": "reb",
    "assist": "ast", "dime": "ast",
    "steal": "stl",
    "block": "blk",
    "turnover": "tov", "to": "tov",
    "foul": "pf",
}

MISS = {"two": "2pa", "2": "2pa", "three": "3pa", "3": "3pa", "ft": "fta"}

FOUL_LIMIT = 5


def _ok(player, event):
    return {"ok": True, "player": player, "event": event}


def _err(code):
    return {"ok": False, "error": code}


def _parse(tokens):
    """Return ("undo",), ("sub", in, out), ("stat", name, event) or None."""
    n = len(tokens)
    if n == 0:
        return None
    if tokens == ["undo"]:
        return ("undo",)
    if n == 4 and tokens[0] == "sub" and tokens[2] == "for":
        return ("sub", tokens[1], tokens[3])
    if n == 2 and tokens[0] == "foul":
        event = ONE_WORD.get(tokens[1])
        alt = ("stat", "foul", event) if event else None
        return ("stat", tokens[1], "pf", alt)
    name, rest = tokens[0], tokens[1:]
    event = None
    if len(rest) == 1:
        event = ONE_WORD.get(rest[0])
    elif rest == ["free", "throw"]:
        event = "ftm"
    elif len(rest) == 2 and rest[0] == "and" and rest[1] in ("one", "1"):
        event = "and1"
    elif len(rest) == 2 and rest[0] == "miss":
        event = MISS.get(rest[1])
    elif rest == ["miss", "free", "throw"]:
        event = "fta"
    if event is None:
        return None
    return ("stat", name, event)


class BoxScore:
    def __init__(self, roster):
        self._teams = {}
        self._team_of = {}
        self._players = []
        self._lower = {}
        self._stats = {}
        self._on_court = set()
        self._fouled_out = set()
        self._history = []
        for team, names in roster.items():
            self._teams[" ".join(team.split()).casefold()] = team
            for i, name in enumerate(names):
                self._team_of[name] = team
                self._players.append(name)
                self._lower[name.casefold()] = name
                self._stats[name] = {k: 0 for k in STAT_KEYS}
                if i < 5:
                    self._on_court.add(name)

    # ---- name resolution ----
    def _resolve(self, tok):
        tok = tok.casefold()
        if tok in self._lower:
            return self._lower[tok], None
        if len(tok) < 2:
            return None, "unknown_player"
        cands = [p for p in self._players if p.casefold().startswith(tok)]
        if not cands:
            return None, "unknown_player"
        if len(cands) > 1:
            return None, "ambiguous_player"
        return cands[0], None

    # ---- calls ----
    def call(self, line):
        parsed = _parse(line.casefold().split())
        if parsed is None:
            return _err("bad_call")
        kind = parsed[0]
        if (kind == "stat" and parsed[2] == "pf" and len(parsed) == 4):
            # "foul <x>" could also be "<Foul-named player> <event>" (e.g. "foul to"
            # with a player called Foul). Prefer the foul reading; fall back to the
            # other reading only when the foul target does not resolve but it does.
            alt = parsed[3]
            if self._resolve(parsed[1])[1] and alt and not self._resolve(alt[1])[1]:
                parsed = alt
            parsed = parsed[:3]
        if kind == "undo":
            return self._undo()
        if kind == "sub":
            return self._sub(parsed[1], parsed[2])
        return self._stat(parsed[1], parsed[2])

    def _stat(self, tok, event):
        player, error = self._resolve(tok)
        if error:
            return _err(error)
        if player in self._fouled_out:
            return _err("fouled_out")
        if player not in self._on_court:
            return _err("not_on_court")
        deltas = DELTAS[event]
        st = self._stats[player]
        for k, v in deltas.items():
            st[k] += v
        fouled_now = False
        if event == "pf" and st["pf"] >= FOUL_LIMIT:
            fouled_now = True
            self._on_court.discard(player)
            self._fouled_out.add(player)
        self._history.append(("stat", player, deltas, fouled_now))
        return _ok(player, event)

    def _sub(self, in_tok, out_tok):
        p_in, error = self._resolve(in_tok)
        if error:
            return _err(error)
        # P4: a fouled-out <in> is rejected with fouled_out regardless of <out>.
        if p_in in self._fouled_out:
            return _err("fouled_out")
        p_out, error = self._resolve(out_tok)
        if error:
            return _err(error)
        if self._team_of[p_in] != self._team_of[p_out]:
            return _err("bad_call")
        if p_out not in self._on_court or p_in in self._on_court:
            return _err("not_on_court")
        self._on_court.discard(p_out)
        self._on_court.add(p_in)
        self._history.append(("sub", p_in, p_out))
        return _ok(p_in, "sub")

    def _undo(self):
        if not self._history:
            return _err("nothing_to_undo")
        entry = self._history.pop()
        if entry[0] == "stat":
            _, player, deltas, fouled_now = entry
            st = self._stats[player]
            for k, v in deltas.items():
                st[k] -= v
            if fouled_now:
                self._fouled_out.discard(player)
                self._on_court.add(player)
            return _ok(player, "undo")
        _, p_in, p_out = entry
        self._on_court.discard(p_in)
        self._on_court.add(p_out)
        return _ok(p_in, "undo")

    # ---- queries ----
    def player(self, name):
        parts = name.split()
        if len(parts) != 1:
            raise KeyError(name)
        player, error = self._resolve(parts[0])
        if error:
            raise KeyError(name)
        out = dict(self._stats[player])
        out["on_court"] = player in self._on_court
        return out

    def team_score(self, team):
        key = " ".join(team.split()).casefold()
        if key not in self._teams:
            raise KeyError(team)
        t = self._teams[key]
        return sum(self._stats[p]["pts"] for p in self._players if self._team_of[p] == t)
