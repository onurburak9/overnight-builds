# Spec T1: courtside_box

Write a single Python 3 module `courtside_box.py` (standard library only) that turns spoken
basketball stat calls, one string per call, into a box score.

## API

```python
class BoxScore:
    def __init__(self, roster: dict[str, list[str]]): ...
    def call(self, line: str) -> dict: ...
    def player(self, name: str) -> dict: ...
    def team_score(self, team: str) -> int: ...
```

- `roster` maps a team name to its player names, e.g. `{"Home": ["Kai", "Maya", "Jo"], "Away":
  ["Sam", "Lee"]}`. Player names are unique across teams. (R1)
- All matching of call words and player names is case-insensitive; extra spaces are ignored. (R2)

## Call grammar (each `line` is one call)

| Call | Meaning | Clause |
| --- | --- | --- |
| `<name> two` / `<name> 2` | made 2-point field goal: +2 pts, +1 FGM, +1 FGA | C1 |
| `<name> three` / `<name> 3` | made 3: +3 pts, +1 FGM, +1 FGA, +1 3PM, +1 3PA | C2 |
| `<name> miss two` / `<name> miss 2` | missed 2: +1 FGA | C3 |
| `<name> miss three` / `<name> miss 3` | missed 3: +1 FGA, +1 3PA | C3 |
| `<name> free throw` / `<name> ft` | made free throw: +1 pt, +1 FTM, +1 FTA | C4 |
| `<name> miss free throw` / `<name> miss ft` | +1 FTA | C4 |
| `<name> board` / `<name> rebound` | +1 REB | C5 |
| `<name> assist` / `<name> dime` | +1 AST | C5 |
| `<name> steal` | +1 STL | C5 |
| `<name> block` | +1 BLK | C5 |
| `<name> turnover` / `<name> to` | +1 TOV | C5 |
| `foul <name>` / `<name> foul` | +1 PF | C6 |
| `<name> and one` / `<name> and 1` | made 2 plus a made free throw: +3 pts, +1 FGM, +1 FGA, +1 FTM, +1 FTA | C7 |
| `undo` | reverse the most recent call that changed the box (repeatable, back to the start) | C8 |
| `sub <in> for <out>` | substitution; see C9 | C9 |

- A player name may also be given by any unique prefix of at least 2 letters ("ma" -> Maya).
  If the prefix matches more than one player, or no player, the call is rejected. An exact full
  name always wins over a prefix of a longer name (roster "Jo", "Jordan": "jo" is Jo). (N1)
- Player names are a single word. (N2)

## Return value of `call`

- Accepted: `{"ok": True, "player": <roster spelling>, "event": <event>}` where event is one of
  `"2pm"`, `"3pm"`, `"2pa"`, `"3pa"`, `"ftm"`, `"fta"`, `"reb"`, `"ast"`, `"stl"`, `"blk"`,
  `"tov"`, `"pf"`, `"and1"`, `"undo"`, `"sub"`. For `undo`, `"player"` is the player of the
  reversed call (for a reversed sub, the player who came in); for `sub`, it is the player coming
  in. Missed shots use `2pa` / `3pa`, missed free throws `fta`. (V1)
- Rejected: `{"ok": False, "error": <code>}` with code `"unknown_player"`, `"ambiguous_player"`,
  `"bad_call"` (anything not matching the grammar, including empty lines), `"nothing_to_undo"`,
  `"not_on_court"` or `"fouled_out"`. A rejected call changes nothing and is not undoable. (V2)

## On-court rules

- Each team starts with its first 5 roster players on court (all of them if 5 or fewer). (P1)
- Only players on court can get stats or fouls; a call naming a bench player is rejected with
  `not_on_court`. (P2)
- `sub <in> for <out>`: `<in>` must be on the bench and `<out>` on court, same team; otherwise
  `bad_call` (different teams) or `not_on_court` (out not on court, or in already on court). (P3)
- A player with 5 fouls is fouled out: the 5th foul is accepted, then the player is removed from
  the court and any later call naming them (except as `<out>`, which is impossible as they are
  off court) is rejected with `fouled_out`, including `sub <them> for X`. Undoing the 5th foul
  puts the player back on court and clears the fouled-out state. (P4)

## Queries

- `player(name)` takes a full name or valid prefix and returns a dict with integer keys `pts`,
  `fgm`, `fga`, `3pm`, `3pa`, `ftm`, `fta`, `reb`, `ast`, `stl`, `blk`, `tov`, `pf` and boolean
  `on_court`. Unknown or ambiguous name: raise `KeyError`. (Q1)
- `team_score(team)` returns the team's points; team name matched case-insensitively; unknown
  team raises `KeyError`. (Q2)
