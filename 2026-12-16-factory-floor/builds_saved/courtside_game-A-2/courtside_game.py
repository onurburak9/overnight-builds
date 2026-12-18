"""courtside_game: run a pickup basketball game from spoken stat calls."""

import copy
import re

_STAT_KEYS = ("pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta",
              "reb", "ast", "stl", "tov", "pf")

_CLOCK_RE = re.compile(r"^(0|[1-9][0-9]*):([0-5][0-9])$")

# stat call words (after the name) -> (event, deltas)
_STAT_CALLS = {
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

_EVENT_DELTAS = {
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


def _fmt(sec):
    return "%d:%02d" % (sec // 60, sec % 60)


class _Reject(Exception):
    def __init__(self, code):
        Exception.__init__(self, code)
        self.code = code


class Game:
    def __init__(self, roster, periods=4, period_len=600, ot_len=300, timeouts=4):
        if not isinstance(roster, dict) or len(roster) != 2:
            raise ValueError("roster must map exactly two teams")
        self.teams = list(roster.keys())
        self.roster = {t: list(ps) for t, ps in roster.items()}
        self.periods = periods
        self.period_len = period_len
        self.ot_len = ot_len
        self.player_team = {}
        self.order = []  # all players in roster order (home first)
        seen = set()
        for t in self.teams:
            for p in self.roster[t]:
                if p.lower() in seen:
                    raise ValueError("duplicate player name: %s" % p)
                seen.add(p.lower())
                self.player_team[p] = t
                self.order.append(p)
        self.period = 1
        self.game_over = False
        self.s = {
            "stats": {p: dict({k: 0 for k in _STAT_KEYS}, sec=0) for p in self.order},
            "on_court": {t: list(self.roster[t][:5]) for t in self.teams},
            "fouled_out": set(),
            "team_fouls": {t: 0 for t in self.teams},
            "timeouts": {t: timeouts for t in self.teams},
            "cur": period_len,
        }
        self.history = []  # (snapshot, player) for undo in the current period

    # ---------------------------------------------------------------- helpers
    def _plen(self):
        return self.period_len if self.period <= self.periods else self.ot_len

    def _resolve(self, word):
        w = word.lower()
        for p in self.order:
            if p.lower() == w:
                return p
        if len(w) < 2:
            raise _Reject("unknown_player")
        hits = [p for p in self.order if p.lower().startswith(w)]
        if not hits:
            raise _Reject("unknown_player")
        if len(hits) > 1:
            raise _Reject("ambiguous_player")
        return hits[0]

    def _team(self, word):
        w = word.strip().lower()
        for t in self.teams:
            if t.lower() == w:
                return t
        return None

    def _on_court(self, p):
        return p in self.s["on_court"][self.player_team[p]]

    def _advance(self, c):
        s = self.s
        dt = s["cur"] - c
        if dt > 0:
            for t in self.teams:
                for p in s["on_court"][t]:
                    s["stats"][p]["sec"] += dt
        s["cur"] = c

    def _parse_clock(self, clock):
        if not isinstance(clock, str):
            raise _Reject("bad_clock")
        m = _CLOCK_RE.match(clock)
        if not m:
            raise _Reject("bad_clock")
        c = int(m.group(1)) * 60 + int(m.group(2))
        if c > self._plen() or c > self.s["cur"]:
            raise _Reject("bad_clock")
        return c

    def _parse(self, line):
        toks = line.lower().split() if isinstance(line, str) else []
        if not toks:
            raise _Reject("bad_call")
        if toks == ["end", "period"]:
            return ("end",)
        if toks == ["undo"]:
            return ("undo",)
        if len(toks) == 2 and toks[0] == "timeout":
            team = self._team(toks[1])
            if team is None:
                raise _Reject("bad_call")
            return ("timeout", team)
        if len(toks) == 2 and toks[0] == "foul":
            return ("foul", toks[1])
        if len(toks) == 4 and toks[0] == "sub" and toks[2] == "for":
            return ("sub", toks[1], toks[3])
        if len(toks) >= 2:
            ev = _STAT_CALLS.get(tuple(toks[1:]))
            if ev is not None:
                return ("stat", toks[0], ev)
        raise _Reject("bad_call")

    # -------------------------------------------------------------------- API
    def call(self, line, clock):
        try:
            return self._call(line, clock)
        except _Reject as e:
            return {"ok": False, "error": e.code}

    def _call(self, line, clock):
        if self.game_over:
            raise _Reject("game_over")
        cmd = self._parse(line)
        c = self._parse_clock(clock)
        kind = cmd[0]
        s = self.s

        if kind == "end":
            if c != 0:
                raise _Reject("bad_clock")
            self._advance(0)
            self._end_period()
            return {"ok": True, "player": None, "event": "end_period",
                    "game_over": self.game_over}

        if kind == "undo":
            if not self.history:
                raise _Reject("nothing_to_undo")
            snap, player = self.history.pop()
            self.s = snap
            self._advance(c)
            return {"ok": True, "player": player, "event": "undo"}

        if kind == "timeout":
            team = cmd[1]
            if s["timeouts"][team] <= 0:
                raise _Reject("no_timeouts")
            self._push(None)
            self._advance(c)
            s = self.s
            s["timeouts"][team] -= 1
            return {"ok": True, "player": None, "event": "timeout",
                    "team": team, "left": s["timeouts"][team]}

        if kind == "sub":
            pin = self._resolve(cmd[1])
            pout = self._resolve(cmd[2])
            if pin in s["fouled_out"]:
                raise _Reject("fouled_out")
            team = self.player_team[pin]
            if self.player_team[pout] != team:
                raise _Reject("bad_call")
            if not self._on_court(pout) or self._on_court(pin):
                raise _Reject("not_on_court")
            self._push(pin)
            self._advance(c)
            court = self.s["on_court"][team]
            court.remove(pout)
            court.append(pin)
            court.sort(key=self.order.index)
            return {"ok": True, "player": pin, "event": "sub"}

        # stat or foul on a player
        p = self._resolve(cmd[1])
        if p in s["fouled_out"]:
            raise _Reject("fouled_out")
        if not self._on_court(p):
            raise _Reject("not_on_court")
        self._push(p)
        self._advance(c)
        s = self.s
        st = s["stats"][p]
        if kind == "foul":
            team = self.player_team[p]
            st["pf"] += 1
            s["team_fouls"][team] += 1
            if st["pf"] >= 5:
                s["fouled_out"].add(p)
                s["on_court"][team].remove(p)
            return {"ok": True, "player": p, "event": "pf",
                    "bonus": s["team_fouls"][team] >= 5}
        ev = cmd[2]
        for k, v in _EVENT_DELTAS[ev].items():
            st[k] += v
        return {"ok": True, "player": p, "event": ev}

    def _push(self, player):
        self.history.append((copy.deepcopy(self.s), player))

    def _end_period(self):
        self.history = []
        if self.period >= self.periods:
            a, b = (self.team_score(t) for t in self.teams)
            if a != b:
                self.game_over = True
                return
        self.period += 1
        self.s["cur"] = self._plen()
        for t in self.teams:
            self.s["team_fouls"][t] = 0

    def player(self, name):
        if not isinstance(name, str):
            raise KeyError(name)
        try:
            p = self._resolve(name.strip())
        except _Reject:
            raise KeyError(name)
        d = dict(self.s["stats"][p])
        d["on_court"] = self._on_court(p)
        d["fouled_out"] = p in self.s["fouled_out"]
        return d

    def team_score(self, team):
        t = self._team(team) if isinstance(team, str) else None
        if t is None:
            raise KeyError(team)
        return sum(self.s["stats"][p]["pts"] for p in self.roster[t])

    def state(self):
        s = self.s
        return {
            "period": self.period,
            "clock": _fmt(s["cur"]),
            "game_over": self.game_over,
            "team_fouls": dict(s["team_fouls"]),
            "timeouts_left": dict(s["timeouts"]),
            "on_court": {t: [p for p in self.roster[t] if p in s["on_court"][t]]
                         for t in self.teams},
        }

    # ----------------------------------------------------------------- report
    @staticmethod
    def _row(name, mn, pts, fg, p3, ft, reb, ast, pf):
        return (name.ljust(10) + " " + mn.rjust(5) + " " + pts.rjust(3) + " " +
                fg.rjust(5) + " " + p3.rjust(5) + " " + ft.rjust(5) + " " +
                reb.rjust(3) + " " + ast.rjust(3) + " " + pf.rjust(2))

    def report(self):
        home, away = self.teams
        hs, as_ = self.team_score(home), self.team_score(away)
        if self.game_over:
            label = "FINAL" + (" (OT)" if self.period > self.periods else "")
        elif self.period <= self.periods:
            label = "Q%d %s" % (self.period, _fmt(self.s["cur"]))
        else:
            label = "OT%d %s" % (self.period - self.periods, _fmt(self.s["cur"]))
        lines = ["%s %d - %d %s  %s" % (home, hs, as_, away, label)]
        for i, t in enumerate(self.teams):
            if i:
                lines.append("")
            lines.append(t)
            lines.append(self._row("NAME", "MIN", "PTS", "FG", "3P", "FT",
                                   "REB", "AST", "PF"))
            stats = self.s["stats"]
            shown = [p for p in self.roster[t]
                     if stats[p]["sec"] > 0 or any(stats[p][k] for k in _STAT_KEYS)]
            idx = {p: n for n, p in enumerate(self.roster[t])}
            shown.sort(key=lambda p: (-stats[p]["pts"], idx[p]))
            for p in shown:
                st = stats[p]
                name = p[:9] + "*" if p in self.s["fouled_out"] else p
                lines.append(self._row(
                    name, _fmt(st["sec"]), str(st["pts"]),
                    "%d-%d" % (st["fgm"], st["fga"]),
                    "%d-%d" % (st["3pm"], st["3pa"]),
                    "%d-%d" % (st["ftm"], st["fta"]),
                    str(st["reb"]), str(st["ast"]), str(st["pf"])))
            tot = {k: sum(stats[p][k] for p in self.roster[t]) for k in _STAT_KEYS}
            lines.append(self._row(
                "TOTAL", "", str(tot["pts"]),
                "%d-%d" % (tot["fgm"], tot["fga"]),
                "%d-%d" % (tot["3pm"], tot["3pa"]),
                "%d-%d" % (tot["ftm"], tot["fta"]),
                str(tot["reb"]), str(tot["ast"]), str(tot["pf"])))
        return "\n".join(lines)
