"""Reference implementation for spec M1 (courtside_game). Hidden from builders.

State is rebuilt by replaying the list of accepted calls, which makes undo exact.
"""
import re

KEYS = ["pts", "fgm", "fga", "3pm", "3pa", "ftm", "fta", "reb", "ast", "stl", "tov", "pf"]
DELTAS = {
    "2pm": {"pts": 2, "fgm": 1, "fga": 1},
    "3pm": {"pts": 3, "fgm": 1, "fga": 1, "3pm": 1, "3pa": 1},
    "2pa": {"fga": 1},
    "3pa": {"fga": 1, "3pa": 1},
    "ftm": {"pts": 1, "ftm": 1, "fta": 1},
    "fta": {"fta": 1},
    "reb": {"reb": 1}, "ast": {"ast": 1}, "stl": {"stl": 1}, "tov": {"tov": 1},
    "pf": {"pf": 1},
}
SUFFIX = {
    ("two",): "2pm", ("2",): "2pm", ("three",): "3pm", ("3",): "3pm",
    ("miss", "two"): "2pa", ("miss", "2"): "2pa", ("miss", "three"): "3pa", ("miss", "3"): "3pa",
    ("free", "throw"): "ftm", ("ft",): "ftm", ("miss", "free", "throw"): "fta", ("miss", "ft"): "fta",
    ("board",): "reb", ("rebound",): "reb", ("assist",): "ast", ("steal",): "stl", ("turnover",): "tov",
}
CLOCK_RE = re.compile(r"^(\d+):([0-5]\d)$")


def fmt(sec):
    return f"{sec // 60}:{sec % 60:02d}"


class Game:
    def __init__(self, roster, periods=4, period_len=600, ot_len=300, timeouts=4):
        self.team_names = list(roster)
        self.players = {t: list(ps) for t, ps in roster.items()}
        self.team_of = {p: t for t, ps in self.players.items() for p in ps}
        self.names = [p for t in self.team_names for p in self.players[t]]
        self.periods, self.period_len, self.ot_len, self.timeouts = periods, period_len, ot_len, timeouts
        self.events = []          # accepted, not undone: dicts with period, t, kind, ...
        self.period = 1
        self.last = {}            # period -> last accepted clock (seconds left)
        self.over = False
        self._rebuild()

    # ---------- helpers ----------
    def plen(self, p):
        return self.period_len if p <= self.periods else self.ot_len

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

    def _team(self, word):
        for t in self.team_names:
            if t.lower() == word.lower():
                return t
        return None

    # ---------- replay ----------
    def _rebuild(self):
        st = {p: {k: 0 for k in KEYS} for p in self.names}
        sec = {p: 0 for p in self.names}
        on = {t: list(self.players[t][:5]) for t in self.team_names}
        out = set()
        tfouls = {t: 0 for t in self.team_names}
        tos = {t: self.timeouts for t in self.team_names}

        def run(cursor, t):
            for team in self.team_names:
                for p in on[team]:
                    sec[p] += cursor - t
            return t

        for per in range(1, self.period + 1):
            cursor = self.plen(per)
            tfouls = {t: 0 for t in self.team_names}
            for e in [e for e in self.events if e["period"] == per]:
                cursor = run(cursor, e["t"])
                k = e["kind"]
                if k in DELTAS:
                    p = e["player"]
                    for kk, v in DELTAS[k].items():
                        st[p][kk] += v
                    if k == "pf":
                        tfouls[self.team_of[p]] += 1
                        if st[p]["pf"] >= 5:
                            out.add(p)
                            on[self.team_of[p]].remove(p)
                elif k == "sub":
                    team = self.team_of[e["player"]]
                    on[team].remove(e["out"])
                    on[team].append(e["player"])
                elif k == "timeout":
                    tos[e["team"]] -= 1
            end = 0 if per < self.period or self.over else self.last.get(per)
            if end is not None:
                cursor = run(cursor, end)
        self.st, self.sec, self.out, self.tfouls, self.tos = st, sec, out, tfouls, tos
        self.on = {t: [p for p in self.players[t] if p in on[t]] for t in self.team_names}

    # ---------- calls ----------
    def call(self, line, clock):
        if self.over:
            return {"ok": False, "error": "game_over"}
        w = line.lower().split()
        parsed = self._parse(w)
        if parsed is None:
            return {"ok": False, "error": "bad_call"}
        m = CLOCK_RE.match(clock.strip()) if isinstance(clock, str) else None
        if not m:
            return {"ok": False, "error": "bad_clock"}
        t = int(m.group(1)) * 60 + int(m.group(2))
        if t > self.plen(self.period):
            return {"ok": False, "error": "bad_clock"}
        last = self.last.get(self.period)
        if last is not None and t > last:
            return {"ok": False, "error": "bad_clock"}
        kind = parsed[0]
        if kind == "end":
            if t != 0:
                return {"ok": False, "error": "bad_clock"}
            self.last[self.period] = 0
            scores = [self.team_score(x) for x in self.team_names]
            if self.period >= self.periods and scores[0] != scores[1]:
                self.over = True
            else:
                self.period += 1
            self._rebuild()
            return {"ok": True, "player": None, "event": "end_period", "game_over": self.over}
        if kind == "undo":
            mine = [i for i, e in enumerate(self.events) if e["period"] == self.period]
            if not mine:
                return {"ok": False, "error": "nothing_to_undo"}
            e = self.events.pop(mine[-1])
            self.last[self.period] = t
            self._rebuild()
            return {"ok": True, "player": e.get("player"), "event": "undo"}
        if kind == "timeout":
            team = self._team(parsed[1])
            if team is None:
                return {"ok": False, "error": "bad_call"}
            if self.tos[team] <= 0:
                return {"ok": False, "error": "no_timeouts"}
            self._accept({"kind": "timeout", "team": team, "player": None}, t)
            return {"ok": True, "player": None, "event": "timeout", "team": team, "left": self.tos[team]}
        if kind == "sub":
            pin, err = self._resolve(parsed[1])
            if err:
                return {"ok": False, "error": err}
            pout, err = self._resolve(parsed[2])
            if err:
                return {"ok": False, "error": err}
            if pin in self.out:
                return {"ok": False, "error": "fouled_out"}
            if self.team_of[pin] != self.team_of[pout]:
                return {"ok": False, "error": "bad_call"}
            team = self.team_of[pin]
            if pout not in self.on[team] or pin in self.on[team]:
                return {"ok": False, "error": "not_on_court"}
            self._accept({"kind": "sub", "player": pin, "out": pout}, t)
            return {"ok": True, "player": pin, "event": "sub"}
        # stat
        _, word, ev = parsed
        p, err = self._resolve(word)
        if err:
            return {"ok": False, "error": err}
        if p in self.out:
            return {"ok": False, "error": "fouled_out"}
        if p not in self.on[self.team_of[p]]:
            return {"ok": False, "error": "not_on_court"}
        self._accept({"kind": ev, "player": p}, t)
        r = {"ok": True, "player": p, "event": ev}
        if ev == "pf":
            r["bonus"] = self.tfouls[self.team_of[p]] >= 5
        return r

    def _accept(self, e, t):
        e.update(period=self.period, t=t)
        self.events.append(e)
        self.last[self.period] = t
        self._rebuild()

    def _parse(self, w):
        if not w:
            return None
        if w == ["end", "period"]:
            return ("end",)
        if w == ["undo"]:
            return ("undo",)
        if w[0] == "timeout":
            return ("timeout", w[1]) if len(w) == 2 else None
        if w[0] == "sub":
            return ("sub", w[1], w[3]) if len(w) == 4 and w[2] == "for" else None
        if w[0] == "foul":
            return ("stat", w[1], "pf") if len(w) == 2 else None
        ev = SUFFIX.get(tuple(w[1:]))
        return ("stat", w[0], ev) if ev else None

    # ---------- queries ----------
    def player(self, name):
        p, err = self._resolve(name)
        if err:
            raise KeyError(name)
        d = dict(self.st[p])
        d["sec"] = self.sec[p]
        d["on_court"] = p in self.on[self.team_of[p]]
        d["fouled_out"] = p in self.out
        return d

    def team_score(self, team):
        t = self._team(team.strip()) if isinstance(team, str) else None
        if t is None:
            raise KeyError(team)
        return sum(self.st[p]["pts"] for p in self.players[t])

    def _clock_now(self):
        last = self.last.get(self.period)
        return self.plen(self.period) if last is None else last

    def state(self):
        return {"period": self.period, "clock": fmt(self._clock_now()), "game_over": self.over,
                "team_fouls": dict(self.tfouls), "timeouts_left": dict(self.tos),
                "on_court": {t: list(self.on[t]) for t in self.team_names}}

    def report(self):
        home, away = self.team_names
        if self.over:
            label = "FINAL" + (" (OT)" if self.period > self.periods else "")
        elif self.period <= self.periods:
            label = f"Q{self.period} {fmt(self._clock_now())}"
        else:
            label = f"OT{self.period - self.periods} {fmt(self._clock_now())}"
        lines = [f"{home} {self.team_score(home)} - {self.team_score(away)} {away}  {label}"]

        def row(name, mn, s):
            return (name.ljust(10) + " " + mn.rjust(5) + " " + str(s["pts"]).rjust(3) + " "
                    + f"{s['fgm']}-{s['fga']}".rjust(5) + " " + f"{s['3pm']}-{s['3pa']}".rjust(5) + " "
                    + f"{s['ftm']}-{s['fta']}".rjust(5) + " " + str(s["reb"]).rjust(3) + " "
                    + str(s["ast"]).rjust(3) + " " + str(s["pf"]).rjust(2))

        header = ("NAME".ljust(10) + " " + "MIN".rjust(5) + " " + "PTS".rjust(3) + " " + "FG".rjust(5) + " "
                  + "3P".rjust(5) + " " + "FT".rjust(5) + " " + "REB".rjust(3) + " " + "AST".rjust(3) + " " + "PF".rjust(2))
        for i, team in enumerate((home, away)):
            if i:
                lines.append("")
            lines.append(team)
            lines.append(header)
            ps = [p for p in self.players[team]
                  if self.sec[p] > 0 or any(self.st[p][k] for k in KEYS)]
            order = {p: j for j, p in enumerate(self.players[team])}
            ps.sort(key=lambda p: (-self.st[p]["pts"], order[p]))
            for p in ps:
                name = p[:9] + "*" if p in self.out else p
                lines.append(row(name, fmt(self.sec[p]), self.st[p]))
            tot = {k: sum(self.st[p][k] for p in self.players[team]) for k in KEYS}
            lines.append(row("TOTAL", "", tot))
        return "\n".join(lines)
