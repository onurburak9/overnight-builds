"""Game state: apply events (with undo and fixes) and build a box score."""
from __future__ import annotations
import copy
from collections import defaultdict
from .parser import Event
from .names import Roster

STATS = ["PTS", "FGM", "FGA", "3PM", "3PA", "FTM", "FTA", "REB", "OREB", "AST", "STL", "BLK", "TOV", "PF"]


class Game:
    def __init__(self, roster: Roster):
        self.roster = roster
        self.log: list[Event] = []      # applied events, in order
        self.ignored: list[Event] = []

    def apply(self, e: Event) -> str:
        """Apply one parsed event. Returns a short spoken-style confirmation."""
        if e.kind == "none":
            self.ignored.append(e)
            return ""
        if e.kind == "undo":
            if self.log:
                gone = self.log.pop()
                return f"Removed {describe(gone)}."
            return "Nothing to undo."
        if e.kind == "fix_player":
            if not self.log:
                return "Nothing to fix."
            last = self.log[-1]
            last.player, last.team = e.player, e.team
            return f"Changed to {describe(last)}."
        if e.kind == "fix_points":
            for last in reversed(self.log):
                if last.kind == "shot":
                    last.points = e.points
                    return f"Changed to {describe(last)}."
            return "No shot to fix."
        if e.kind == "and1":
            for last in reversed(self.log):
                if last.kind == "shot" and last.made:
                    e = copy.copy(e)
                    e.player, e.team = last.player, last.team
                    break
        self.log.append(e)
        return describe(e) + "." + (f" {self.score_line()}" if e.kind == "shot" and e.made else "")

    def box(self) -> dict:
        b = {p.name: {s: 0 for s in STATS} | {"team": p.team} for p in self.roster.players}
        for e in self.log:
            if e.player not in b:
                continue
            r = b[e.player]
            if e.kind == "shot":
                if e.points == 1:
                    r["FTA"] += 1
                    r["FTM"] += int(bool(e.made))
                else:
                    r["FGA"] += 1
                    r["FGM"] += int(bool(e.made))
                    if e.points == 3:
                        r["3PA"] += 1
                        r["3PM"] += int(bool(e.made))
                if e.made:
                    r["PTS"] += e.points
                    if e.assist in b:
                        b[e.assist]["AST"] += 1
            elif e.kind == "reb":
                r["REB"] += 1
                r["OREB"] += int(bool(e.offensive))
            elif e.kind == "ast":
                r["AST"] += 1
            elif e.kind == "stl":
                r["STL"] += 1
            elif e.kind == "blk":
                r["BLK"] += 1
            elif e.kind == "tov":
                r["TOV"] += 1
            elif e.kind == "foul":
                r["PF"] += 1
        return b

    def score(self) -> dict:
        s = defaultdict(int)
        for p in self.roster.players:
            s[p.team] += 0
        for name, r in self.box().items():
            s[r["team"]] += r["PTS"]
        return dict(s)

    def score_line(self) -> str:
        s = self.score()
        return ", ".join(f"{t} {v}" for t, v in s.items())


def describe(e: Event) -> str:
    if e.kind == "shot":
        what = {1: "free throw", 2: "two", 3: "three"}[e.points]
        return f"{e.player} {what} {'good' if e.made else 'miss'}" + (f", assist {e.assist}" if e.assist else "")
    names = {"reb": "rebound", "ast": "assist", "stl": "steal", "blk": "block", "tov": "turnover", "foul": "foul",
             "and1": "and one"}
    if e.kind == "sub":
        return f"{e.player} in for {e.other}"
    return f"{names.get(e.kind, e.kind)} {e.player or ''}".strip()
