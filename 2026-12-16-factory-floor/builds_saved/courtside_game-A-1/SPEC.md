# Spec M1: courtside_game

Write a single Python 3 module `courtside_game.py` (standard library only) that runs a pickup
basketball game from spoken stat calls: box score, game clock, periods and overtime, minutes
played, team fouls and the bonus, timeouts, and a fixed-format text report.

## API

```python
class Game:
    def __init__(self, roster: dict[str, list[str]], periods: int = 4, period_len: int = 600,
                 ot_len: int = 300, timeouts: int = 4): ...
    def call(self, line: str, clock: str) -> dict: ...
    def player(self, name: str) -> dict: ...
    def team_score(self, team: str) -> int: ...
    def state(self) -> dict: ...
    def report(self) -> str: ...
```

- `roster` maps exactly two team names to player names; the first key is the home team. Player
  names and team names are one word each; player names are unique across teams,
  case-insensitively. (R1)
- Call words, player names and team names are matched case-insensitively; extra spaces are
  ignored. (R2)

## Clock (K)

- `clock` is the time left in the current period as `"M:SS"` (minutes without padding, seconds
  two digits, e.g. `"9:58"`, `"0:07"`, `"10:00"`). Anything else, or a time greater than the
  current period's length, is rejected with `bad_clock`. (K1)
- Within a period the clock never goes up: a call whose clock is later (more time left) than the
  last accepted call's clock in this period is rejected with `bad_clock`. Equal is fine. The first
  call of a period may use any valid clock. (K2)
- `end period` ends the current period (its clock must be `"0:00"`, else `bad_clock`). The next
  period starts at full length. Periods 1..`periods` are regulation; after regulation, if the
  score is tied, an overtime period of `ot_len` seconds follows, and again after each tied
  overtime; otherwise the game is over. (K3)
- When the game is over, every call (including `undo`) is rejected with `game_over`. (K4)
- A rejected call never changes anything, including the clock. (K5)

## Stat calls (C)

Same as a simple box score; `<name>` is a full player name or a unique prefix of at least 2
letters, and an exact full name beats a prefix of a longer name. A prefix matching several
players is `ambiguous_player`; no match (or a 1-letter non-exact prefix) is `unknown_player`.

| Call | Effect | Event |
| --- | --- | --- |
| `<name> two` / `<name> 2` | +2 pts, +1 FGM, +1 FGA | `2pm` |
| `<name> three` / `<name> 3` | +3 pts, +1 FGM, +1 FGA, +1 3PM, +1 3PA | `3pm` |
| `<name> miss two` / `<name> miss 2` | +1 FGA | `2pa` |
| `<name> miss three` / `<name> miss 3` | +1 FGA, +1 3PA | `3pa` |
| `<name> free throw` / `<name> ft` | +1 pt, +1 FTM, +1 FTA | `ftm` |
| `<name> miss free throw` / `<name> miss ft` | +1 FTA | `fta` |
| `<name> board` / `<name> rebound` | +1 REB | `reb` |
| `<name> assist` | +1 AST | `ast` |
| `<name> steal` | +1 STL | `stl` |
| `<name> turnover` | +1 TOV | `tov` |
| `foul <name>` | +1 PF (see F) | `pf` |

(C1) Only players on court can be named in a stat call (`not_on_court`); a fouled-out player
gives `fouled_out` instead (checked first).

## Substitutions and minutes (S)

- Each team starts with its first 5 roster players on court (all if fewer). (S1)
- `sub <in> for <out>`: same team, `<in>` on the bench and not fouled out, `<out>` on court.
  Errors, checked in this order: unknown/ambiguous name (either), `fouled_out` (in), `bad_call`
  (different teams), `not_on_court` (out not on court, or in already on court). Event `sub`,
  player = `<in>`. (S2)
- Minutes: a player earns the seconds of game clock that run while they are on court. Players on
  court at the end of a period earn the time up to `0:00`; the lineup carries over into the next
  period unchanged. (S3)
- Seconds are counted up to the last accepted clock: a call at clock `c` moves the game time to
  `c`, and everyone on court at that moment has earned the time from the previous accepted
  clock (or the period start) to `c`. A sub at clock `c`: the player going out earns up to `c`,
  the player coming in from `c`. (S3b)
- `player(name)["sec"]` is the total seconds played (int). In the report, minutes are shown as
  `M:SS` of those seconds. (S4)

## Fouls, team fouls and the bonus (F)

- A personal foul counts +1 PF for the player and +1 team foul for that team in the current
  period. Team fouls reset to 0 at the start of every period, overtime included. (F1)
- When a team's team fouls in the period reach 5 or more after a foul, the result of that foul
  call includes `"bonus": True` (the other team now shoots in the bonus); otherwise
  `"bonus": False`. Only `pf` results carry the `bonus` key. (F2)
- The 5th personal foul fouls a player out: removed from court at once (they stop earning
  seconds from that clock), `fouled_out` for later calls naming them. The team may play with
  fewer than 5 until a sub. (F3)

## Timeouts (T)

- `timeout <team>`: each team has `timeouts` for the whole game; a call when none are left is
  rejected with `no_timeouts`. Unknown team is `bad_call`. Event `timeout`, `"player"` is `None`
  and the result has `"team"` (roster spelling) and `"left"` (timeouts left after this one). (T1)

## Undo (U)

- `undo` reverses the most recent accepted call of the current period other than `end period`
  and other than `undo` itself: stats, fouls and team fouls, subs (and the minutes they moved),
  timeouts, fouled-out state. It does not move the clock back: the period's last clock stays
  where it was. Everything else (stats, lineups, seconds played, team fouls, timeouts) is then
  exactly as if the undone call had never been made but the clock had still reached the
  current time (e.g. undoing a sub made at 5:00 when the clock is now 3:00 gives the player who
  went out the 2:00 back, and the player who came in loses it). With nothing to undo in the current period: `nothing_to_undo`. Undo never
  crosses an `end period`. The `undo` call's own clock is checked (K1, K2) and moves the game
  time forward like any accepted call. Event `undo`, player = the reversed call's player (`None` for a
  timeout). (U1)

## Results (V)

- Accepted: `{"ok": True, "player": <roster spelling or None>, "event": <event>}` plus the
  extra keys above (`bonus` for `pf`; `team` and `left` for `timeout`). `end period` returns
  `{"ok": True, "player": None, "event": "end_period", "game_over": <bool>}`. (V1)
- Rejected: `{"ok": False, "error": <code>}`, codes: `bad_call`, `bad_clock`,
  `unknown_player`, `ambiguous_player`, `not_on_court`, `fouled_out`, `nothing_to_undo`,
  `no_timeouts`, `game_over`. Checks run in this order: `game_over` first, then the grammar
  (`bad_call`), then the clock (`bad_clock`), then names and court rules. (V2)

## Queries (Q)

- `player(name)`: dict with int keys `pts`, `fgm`, `fga`, `3pm`, `3pa`, `ftm`, `fta`, `reb`,
  `ast`, `stl`, `tov`, `pf`, `sec` and bool `on_court`, `fouled_out`. Unknown/ambiguous:
  `KeyError`. (Q1)
- `team_score(team)`: points; unknown team `KeyError`. (Q2)
- `state()`: `{"period": int (1-based, overtimes continue the count), "clock": "M:SS" (last
  accepted clock this period, or the full length if none yet), "game_over": bool,
  "team_fouls": {team: int}, "timeouts_left": {team: int}, "on_court": {team: [names in roster
  order]}}`. (Q3)

## Report (P)

`report()` returns lines joined with `"\n"` and no trailing newline:

1. Header: `{home} {hs} - {as} {away}` then two spaces and the period label and clock:
   `Q{n} {clock}` for regulation, `OT{k} {clock}` for the k-th overtime, or `FINAL` (with
   `" (OT)"` appended if the game went to overtime) when the game is over. Example:
   `Home 54 - 50 Away  Q4 2:13`. (P1)
2. For each team (home first): a line with the team name, then the column header, then one line
   per player who has played (`sec > 0`) or has any stat or foul, sorted by points descending,
   then roster order. Then a `TOTAL` line. Then an empty line between the two teams. (P2)
3. Every table line is built as
   `name.ljust(10) + " " + MIN.rjust(5) + " " + PTS.rjust(3) + " " + FG.rjust(5) + " " +
   P3.rjust(5) + " " + FT.rjust(5) + " " + REB.rjust(3) + " " + AST.rjust(3) + " " + PF.rjust(2)`
   where MIN is `M:SS` of `sec`, and FG, P3, FT are `made-attempted` (e.g. `4-9`). The header
   line uses the titles `NAME MIN PTS FG 3P FT REB AST PF` in those slots, giving exactly:
   `NAME         MIN PTS    FG    3P    FT REB AST PF`. A fouled-out player's name gets `*` appended (the name is first cut to 9 characters
   if needed). The `TOTAL` line has `TOTAL` as its name and an empty MIN (5 spaces). (P3)
