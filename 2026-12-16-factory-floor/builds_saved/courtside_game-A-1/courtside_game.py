"""courtside_game: run a pickup basketball game from spoken stat calls."""

import copy
import re

_STAT_KEYS = ("pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta", "reb", "ast", "stl", "tov", "pf")

# action tokens (after the name) -> (event, stat increments)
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

_CLOCK_RE = re.compile(r"^(0|[1-9][0-9]*):([0-5][0-9])$")


def _fmt(sec):
    return "%d:%02d" % (sec // 60, sec % 60)


class _Reject(Exception):
    def __init__(self, code):
        Exception.__init__(self, code)
        self.code = code


class Game:
    def __init__(self, roster, periods=4, period_len=600, ot_len=300, timeouts=4):
        teams = list(roster.keys())
        if len(teams) != 2:
            raise ValueError("roster must have exactly two teams")
        self._teams = teams
        self._periods = periods
        self._period_len = period_len
        self._ot_len = ot_len
        self._roster = {t: list(roster[t]) for t in teams}
        self._team_of = {}
        self._order = []  # all players, roster order (home first)
        for t in teams:
            for p in self._roster[t]:
                self._team_of[p] = t
                self._order.append(p)
        self._period = 1
        self._game_over = False
        stats = {}
        for p in self._order:
            d = {k: 0 for k in _STAT_KEYS}
            d["sec"] = 0
            d["fouled_out"] = False
            stats[p] = d
        self._s = {
            "stats": stats,
            "on_court": {t: list(self._roster[t][:5]) for t in teams},
            "team_fouls": {t: 0 for t in teams},
            "timeouts": {t: timeouts for t in teams},
            "cur": period_len,
        }
        self._history = []  # (snapshot before call, player) for current period

    # ------------------------------------------------------------ helpers
    def _cur_len(self):
        if self._period <= self._periods:
            return self._period_len
        return self._ot_len

    def _resolve(self, name):
        low = name.lower()
        for p in self._order:
            if p.lower() == low:
                return p
        if len(low) < 2:
            raise _Reject("unknown_player")
        matches = [p for p in self._order if p.lower().startswith(low)]
        if not matches:
            raise _Reject("unknown_player")
        if len(matches) > 1:
            raise _Reject("ambiguous_player")
        return matches[0]

    def _find_team(self, name):
        low = name.lower()
        for t in self._teams:
            if t.lower() == low:
                return t
        return None

    def _parse_clock(self, clock):
        if not isinstance(clock, str):
            raise _Reject("bad_clock")
        m = _CLOCK_RE.match(clock.strip())
        if not m:
            raise _Reject("bad_clock")
        sec = int(m.group(1)) * 60 + int(m.group(2))
        if sec > self._cur_len():
            raise _Reject("bad_clock")
        if sec > self._s["cur"]:
            raise _Reject("bad_clock")
        return sec

    @staticmethod
    def _advance(s, sec):
        """Everyone on court earns time from s['cur'] down to sec."""
        delta = s["cur"] - sec
        if delta > 0:
            for t in s["on_court"]:
                for p in s["on_court"][t]:
                    s["stats"][p]["sec"] += delta
        s["cur"] = sec

    def _parse(self, line):
        if not isinstance(line, str):
            raise _Reject("bad_call")
        toks = line.lower().split()
        if not toks:
            raise _Reject("bad_call")
        if toks == ["end", "period"]:
            return ("end",)
        if toks == ["undo"]:
            return ("undo",)
        if toks[0] == "timeout":
            if len(toks) != 2:
                raise _Reject("bad_call")
            team = self._find_team(toks[1])
            if team is None:
                raise _Reject("bad_call")
            return ("timeout", team)
        if toks[0] == "sub" and len(toks) == 4 and toks[2] == "for":
            return ("sub", toks[1], toks[3])
        if toks[0] == "foul" and len(toks) == 2:
            return ("stat", toks[1], "pf")
        if len(toks) >= 2:
            ev = _ACTIONS.get(tuple(toks[1:]))
            if ev is not None:
                return ("stat", toks[0], ev)
        raise _Reject("bad_call")

    # ------------------------------------------------------------ API
    def call(self, line, clock):
        try:
            return self._call(line, clock)
        except _Reject as e:
            return {"ok": False, "error": e.code}

    def _call(self, line, clock):
        if self._game_over:
            raise _Reject("game_over")
        cmd = self._parse(line)
        sec = self._parse_clock(clock)
        kind = cmd[0]

        if kind == "end":
            if sec != 0:
                raise _Reject("bad_clock")
            self._advance(self._s, 0)
            self._history = []
            scores = [self.team_score(t) for t in self._teams]
            if self._period >= self._periods and scores[0] != scores[1]:
                self._game_over = True
            else:
                self._period += 1
                self._s["cur"] = self._cur_len()
                for t in self._teams:
                    self._s["team_fouls"][t] = 0
            return {"ok": True, "player": None, "event": "end_period",
                    "game_over": self._game_over}

        if kind == "undo":
            if not self._history:
                raise _Reject("nothing_to_undo")
            snap, player = self._history.pop()
            self._advance(snap, sec)
            self._s = snap
            return {"ok": True, "player": player, "event": "undo"}

        s = copy.deepcopy(self._s)
        before = copy.deepcopy(self._s)

        if kind == "timeout":
            team = cmd[1]
            if s["timeouts"][team] <= 0:
                raise _Reject("no_timeouts")
            self._advance(s, sec)
            s["timeouts"][team] -= 1
            result = {"ok": True, "player": None, "event": "timeout",
                      "team": team, "left": s["timeouts"][team]}
            player = None

        elif kind == "sub":
            pin = self._resolve(cmd[1])
            pout = self._resolve(cmd[2])
            if s["stats"][pin]["fouled_out"]:
                raise _Reject("fouled_out")
            team = self._team_of[pin]
            if self._team_of[pout] != team:
                raise _Reject("bad_call")
            if pout not in s["on_court"][team] or pin in s["on_court"][team]:
                raise _Reject("not_on_court")
            self._advance(s, sec)
            court = [p for p in s["on_court"][team] if p != pout] + [pin]
            s["on_court"][team] = [p for p in self._roster[team] if p in court]
            result = {"ok": True, "player": pin, "event": "sub"}
            player = pin

        else:  # stat
            p = self._resolve(cmd[1])
            ev = cmd[2]
            team = self._team_of[p]
            if s["stats"][p]["fouled_out"]:
                raise _Reject("fouled_out")
            if p not in s["on_court"][team]:
                raise _Reject("not_on_court")
            self._advance(s, sec)
            st = s["stats"][p]
            result = {"ok": True, "player": p, "event": ev}
            if ev == "pf":
                st["pf"] += 1
                s["team_fouls"][team] += 1
                result["bonus"] = s["team_fouls"][team] >= 5
                if st["pf"] >= 5:
                    st["fouled_out"] = True
                    s["on_court"][team] = [x for x in s["on_court"][team] if x != p]
            else:
                for k, v in _EFFECTS[ev].items():
                    st[k] += v
            player = p

        self._history.append((before, player))
        self._s = s
        return result

    def player(self, name):
        try:
            p = self._resolve(name.strip())
        except (_Reject, AttributeError):
            raise KeyError(name)
        st = self._s["stats"][p]
        d = {k: st[k] for k in _STAT_KEYS}
        d["sec"] = st["sec"]
        d["on_court"] = p in self._s["on_court"][self._team_of[p]]
        d["fouled_out"] = st["fouled_out"]
        return d

    def team_score(self, team):
        t = self._find_team(team.strip()) if isinstance(team, str) else None
        if t is None:
            raise KeyError(team)
        return sum(self._s["stats"][p]["pts"] for p in self._roster[t])

    def state(self):
        s = self._s
        return {
            "period": self._period,
            "clock": _fmt(s["cur"]),
            "game_over": self._game_over,
            "team_fouls": dict(s["team_fouls"]),
            "timeouts_left": dict(s["timeouts"]),
            "on_court": {t: [p for p in self._roster[t] if p in s["on_court"][t]]
                         for t in self._teams},
        }

    # ------------------------------------------------------------ report
    @staticmethod
    def _row(name, mn, pts, fg, p3, ft, reb, ast, pf):
        return (name.ljust(10) + " " + mn.rjust(5) + " " + pts.rjust(3) + " " +
                fg.rjust(5) + " " + p3.rjust(5) + " " + ft.rjust(5) + " " +
                reb.rjust(3) + " " + ast.rjust(3) + " " + pf.rjust(2))

    def report(self):
        home, away = self._teams
        hs, as_ = self.team_score(home), self.team_score(away)
        if self._game_over:
            label = "FINAL" + (" (OT)" if self._period > self._periods else "")
        elif self._period <= self._periods:
            label = "Q%d %s" % (self._period, _fmt(self._s["cur"]))
        else:
            label = "OT%d %s" % (self._period - self._periods, _fmt(self._s["cur"]))
        lines = ["%s %d - %d %s  %s" % (home, hs, as_, away, label)]
        header = self._row("NAME", "MIN", "PTS", "FG", "3P", "FT", "REB", "AST", "PF")
        for i, t in enumerate(self._teams):
            if i:
                lines.append("")
            lines.append(t)
            lines.append(header)
            players = []
            for idx, p in enumerate(self._roster[t]):
                st = self._s["stats"][p]
                if st["sec"] > 0 or any(st[k] for k in _STAT_KEYS):
                    players.append((-st["pts"], idx, p))
            players.sort()
            tot = {k: 0 for k in _STAT_KEYS}
            for p in self._roster[t]:
                for k in _STAT_KEYS:
                    tot[k] += self._s["stats"][p][k]
            for _, _, p in players:
                st = self._s["stats"][p]
                name = p[:9] + "*" if st["fouled_out"] else p
                lines.append(self._row(
                    name, _fmt(st["sec"]), str(st["pts"]),
                    "%d-%d" % (st["fgm"], st["fga"]), "%d-%d" % (st["3pm"], st["3pa"]),
                    "%d-%d" % (st["ftm"], st["fta"]), str(st["reb"]), str(st["ast"]),
                    str(st["pf"])))
            lines.append(self._row(
                "TOTAL", "", str(tot["pts"]),
                "%d-%d" % (tot["fgm"], tot["fga"]), "%d-%d" % (tot["3pm"], tot["3pa"]),
                "%d-%d" % (tot["ftm"], tot["fta"]), str(tot["reb"]), str(tot["ast"]),
                str(tot["pf"])))
        return "\n".join(lines)
