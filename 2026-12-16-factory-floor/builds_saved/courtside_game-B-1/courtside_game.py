"""courtside_game: run a pickup basketball game from spoken stat calls (spec M1)."""
import copy
import re

_CLOCK_RE = re.compile(r"(0|[1-9][0-9]*):([0-5][0-9])")

COUNTERS = ["pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta", "reb", "ast", "stl", "tov", "pf"]

# action words -> (event, counter increments)
_ACTIONS = {
    ("two",): "2pm", ("2",): "2pm",
    ("three",): "3pm", ("3",): "3pm",
    ("miss", "two"): "2pa", ("miss", "2"): "2pa",
    ("miss", "three"): "3pa", ("miss", "3"): "3pa",
    ("free", "throw"): "ftm", ("ft",): "ftm",
    ("miss", "free", "throw"): "fta", ("miss", "ft"): "fta",
    ("board",): "reb", ("rebound",): "reb",
    ("assist",): "ast",
    ("steal",): "stl",
    ("turnover",): "tov",
}

_EFFECTS = {
    "2pm": {"pts": 2, "fgm": 1, "fga": 1},
    "3pm": {"pts": 3, "fgm": 1, "fga": 1, "3pm": 1, "3pa": 1},
    "2pa": {"fga": 1},
    "3pa": {"fga": 1, "3pa": 1},
    "ftm": {"pts": 1, "ftm": 1, "fta": 1},
    "fta": {"fta": 1},
    "reb": {"reb": 1},
    "ast": {"ast": 1},
    "stl": {"stl": 1},
    "tov": {"tov": 1},
}


def _parse_clock(s):
    if not isinstance(s, str):
        return None
    m = _CLOCK_RE.fullmatch(s)
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def _fmt(sec):
    return f"{sec // 60}:{sec % 60:02d}"


def _err(code):
    return {"ok": False, "error": code}


class Game:
    def __init__(self, roster, periods=4, period_len=600, ot_len=300, timeouts=4):
        if len(roster) != 2:
            raise ValueError("roster must have exactly two teams")
        self.teams = list(roster.keys())
        self.team_by_lc = {t.casefold(): t for t in self.teams}
        if len(self.team_by_lc) != 2:
            raise ValueError("team names must differ case-insensitively")
        self.periods = periods
        self.period_len = period_len
        self.ot_len = ot_len
        self.players = {}
        self.lc_names = {}
        for team in self.teams:
            for i, name in enumerate(roster[team]):
                if name.casefold() in self.lc_names:
                    raise ValueError("duplicate player name: %s" % name)
                self.lc_names[name.casefold()] = name
                self.players[name] = {
                    "team": team, "idx": i,
                    "stats": {k: 0 for k in COUNTERS},
                    "sec": 0, "on_court": i < 5, "fouled_out": False,
                }
        self.timeouts_left = {t: timeouts for t in self.teams}
        self.game_over = False
        self.period = 0
        self._start_period()

    # ------------------------------------------------------------ internals

    def _start_period(self):
        self.period += 1
        self.cur_len = self.period_len if self.period <= self.periods else self.ot_len
        self.last_clock = None
        self.time_pos = self.cur_len
        self.team_fouls = {t: 0 for t in self.teams}
        self.log = []
        self.snapshot = (copy.deepcopy(self.players), dict(self.timeouts_left))

    def _resolve(self, token):
        t = token.casefold()
        if t in self.lc_names:
            return self.lc_names[t], None
        if len(t) < 2:
            return None, "unknown_player"
        matches = [n for lc, n in self.lc_names.items() if lc.startswith(t)]
        if not matches:
            return None, "unknown_player"
        if len(matches) > 1:
            return None, "ambiguous_player"
        return matches[0], None

    def _advance(self, c):
        delta = self.time_pos - c
        if delta > 0:
            for p in self.players.values():
                if p["on_court"]:
                    p["sec"] += delta
        self.time_pos = c

    def _apply(self, ev):
        kind = ev["kind"]
        if kind == "stat":
            st = self.players[ev["player"]]["stats"]
            for k, v in _EFFECTS[ev["event"]].items():
                st[k] += v
        elif kind == "foul":
            p = self.players[ev["player"]]
            p["stats"]["pf"] += 1
            self.team_fouls[p["team"]] += 1
            if p["stats"]["pf"] >= 5:
                p["on_court"] = False
                p["fouled_out"] = True
            return {"bonus": self.team_fouls[p["team"]] >= 5}
        elif kind == "sub":
            self.players[ev["out"]]["on_court"] = False
            self.players[ev["player"]]["on_court"] = True
        elif kind == "timeout":
            self.timeouts_left[ev["team"]] -= 1
            return {"team": ev["team"], "left": self.timeouts_left[ev["team"]]}
        return {}

    def _parse(self, line):
        toks = line.casefold().split() if isinstance(line, str) else []
        if not toks:
            return None
        if toks == ["undo"]:
            return {"kind": "undo"}
        if toks == ["end", "period"]:
            return {"kind": "end"}
        # Keyword commands first; if a keyword line does not fit its own grammar,
        # fall back to the stat reading (a player may be named e.g. "Sub").
        # An unknown team in `timeout <team>` is a grammar error (bad_call, V2/T1).
        if toks[0] == "timeout" and len(toks) == 2 and toks[1] in self.team_by_lc:
            return {"kind": "timeout", "team": self.team_by_lc[toks[1]]}
        if toks[0] == "sub" and len(toks) == 4 and toks[2] == "for":
            return {"kind": "sub", "in_tok": toks[1], "out_tok": toks[3]}
        if toks[0] == "foul" and len(toks) == 2:
            return {"kind": "foul", "tok": toks[1], "event": "pf"}
        ev = _ACTIONS.get(tuple(toks[1:]))
        if len(toks) >= 2 and ev:
            return {"kind": "stat", "tok": toks[0], "event": ev}
        return None

    # ------------------------------------------------------------ calls

    def call(self, line, clock):
        if self.game_over:
            return _err("game_over")
        cmd = self._parse(line)
        if cmd is None:
            return _err("bad_call")
        c = _parse_clock(clock)
        if c is None or c > self.cur_len:
            return _err("bad_clock")
        if self.last_clock is not None and c > self.last_clock:
            return _err("bad_clock")
        kind = cmd["kind"]
        if kind == "end" and c != 0:
            return _err("bad_clock")

        ev = None
        if kind in ("stat", "foul"):
            name, e = self._resolve(cmd["tok"])
            if e:
                return _err(e)
            p = self.players[name]
            if p["fouled_out"]:
                return _err("fouled_out")
            if not p["on_court"]:
                return _err("not_on_court")
            ev = {"kind": kind, "player": name, "event": cmd["event"]}
        elif kind == "sub":
            pin, e = self._resolve(cmd["in_tok"])
            if e:
                return _err(e)
            pout, e = self._resolve(cmd["out_tok"])
            if e:
                return _err(e)
            if self.players[pin]["fouled_out"]:
                return _err("fouled_out")
            if self.players[pin]["team"] != self.players[pout]["team"]:
                return _err("bad_call")
            if not self.players[pout]["on_court"] or self.players[pin]["on_court"]:
                return _err("not_on_court")
            ev = {"kind": "sub", "player": pin, "out": pout, "event": "sub"}
        elif kind == "timeout":
            team = cmd["team"]
            if self.timeouts_left[team] <= 0:
                return _err("no_timeouts")
            ev = {"kind": "timeout", "player": None, "team": team, "event": "timeout"}
        elif kind == "undo":
            if not self.log:
                return _err("nothing_to_undo")

        # accepted: mutate
        if ev is not None:
            self._advance(c)
            self.last_clock = c
            ev["clock"] = c
            extra = self._apply(ev)
            self.log.append(ev)
            res = {"ok": True, "player": ev["player"], "event": ev["event"]}
            res.update(extra)
            return res

        if kind == "undo":
            popped = self.log.pop()
            players, tos = self.snapshot
            self.players = copy.deepcopy(players)
            self.timeouts_left = dict(tos)
            self.team_fouls = {t: 0 for t in self.teams}
            self.time_pos = self.cur_len
            for e in self.log:
                self._advance(e["clock"])
                self._apply(e)
            self._advance(c)
            self.last_clock = c
            return {"ok": True, "player": popped["player"], "event": "undo"}

        # end period
        self._advance(0)
        self.last_clock = 0
        home, away = self.teams
        tied = self.team_score(home) == self.team_score(away)
        if self.period < self.periods or tied:
            self._start_period()
        else:
            self.game_over = True
        return {"ok": True, "player": None, "event": "end_period", "game_over": self.game_over}

    # ------------------------------------------------------------ queries

    def player(self, name):
        if not isinstance(name, str):
            raise KeyError(name)
        n, e = self._resolve(name.strip())
        if e:
            raise KeyError(name)
        p = self.players[n]
        d = dict(p["stats"])
        d["sec"] = p["sec"]
        d["on_court"] = p["on_court"]
        d["fouled_out"] = p["fouled_out"]
        return d

    def _team(self, team):
        if not isinstance(team, str) or team.strip().casefold() not in self.team_by_lc:
            raise KeyError(team)
        return self.team_by_lc[team.strip().casefold()]

    def team_score(self, team):
        t = self._team(team)
        return sum(p["stats"]["pts"] for p in self.players.values() if p["team"] == t)

    def state(self):
        clock = self.last_clock if self.last_clock is not None else self.cur_len
        return {
            "period": self.period,
            "clock": _fmt(clock),
            "game_over": self.game_over,
            "team_fouls": dict(self.team_fouls),
            "timeouts_left": dict(self.timeouts_left),
            "on_court": {t: [n for n, p in self.players.items() if p["team"] == t and p["on_court"]]
                         for t in self.teams},
        }

    @staticmethod
    def _row(name, mn, pts, fg, p3, ft, reb, ast, pf):
        return (name.ljust(10) + " " + mn.rjust(5) + " " + str(pts).rjust(3) + " " + fg.rjust(5)
                + " " + p3.rjust(5) + " " + ft.rjust(5) + " " + str(reb).rjust(3) + " "
                + str(ast).rjust(3) + " " + str(pf).rjust(2))

    def report(self):
        home, away = self.teams
        if self.game_over:
            label = "FINAL" + (" (OT)" if self.period > self.periods else "")
        else:
            clock = _fmt(self.last_clock if self.last_clock is not None else self.cur_len)
            if self.period <= self.periods:
                label = "Q%d %s" % (self.period, clock)
            else:
                label = "OT%d %s" % (self.period - self.periods, clock)
        lines = ["%s %d - %d %s  %s" % (home, self.team_score(home), self.team_score(away), away, label)]
        for ti, team in enumerate(self.teams):
            if ti > 0:
                lines.append("")
            lines.append(team)
            lines.append(self._row("NAME", "MIN", "PTS", "FG", "3P", "FT", "REB", "AST", "PF"))
            members = [(n, p) for n, p in self.players.items() if p["team"] == team]
            shown = [(n, p) for n, p in members
                     if p["sec"] > 0 or any(p["stats"][k] for k in COUNTERS)]
            shown.sort(key=lambda np: (-np[1]["stats"]["pts"], np[1]["idx"]))
            tot = {k: 0 for k in COUNTERS}
            for n, p in members:
                for k in COUNTERS:
                    tot[k] += p["stats"][k]
            for n, p in shown:
                s = p["stats"]
                nm = (n[:9] + "*") if p["fouled_out"] else n
                lines.append(self._row(nm, _fmt(p["sec"]), s["pts"], "%d-%d" % (s["fgm"], s["fga"]),
                                       "%d-%d" % (s["3pm"], s["3pa"]), "%d-%d" % (s["ftm"], s["fta"]),
                                       s["reb"], s["ast"], s["pf"]))
            lines.append(self._row("TOTAL", "", tot["pts"], "%d-%d" % (tot["fgm"], tot["fga"]),
                                   "%d-%d" % (tot["3pm"], tot["3pa"]), "%d-%d" % (tot["ftm"], tot["fta"]),
                                   tot["reb"], tot["ast"], tot["pf"]))
        return "\n".join(lines)
