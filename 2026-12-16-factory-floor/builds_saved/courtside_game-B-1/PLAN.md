# PLAN: courtside_game (spec M1)

Module: `courtside_game.py`, Python 3 stdlib only, one public class `Game`.

---

## 1. Clauses

| Id | Restatement |
| --- | --- |
| API | `Game(roster, periods=4, period_len=600, ot_len=300, timeouts=4)` with `call(line, clock) -> dict`, `player(name) -> dict`, `team_score(team) -> int`, `state() -> dict`, `report() -> str`. |
| R1 | Roster has exactly two teams; first key = home. Team and player names are one word each, and player names are unique across teams, ignoring case. |
| R2 | Call words, player names and team names match case-insensitively; extra spaces in the line are ignored. |
| K1 | Clock is `"M:SS"` (minutes not zero-padded, seconds two digits). Any other format, or more time than the current period's length, gives `bad_clock`. |
| K2 | Within a period the clock never goes up: more time left than the last accepted clock gives `bad_clock`. Equal is OK. The first call of a period may use any valid clock. |
| K3 | `end period` needs clock `0:00` (else `bad_clock`). The next period starts at full length. Periods 1..`periods` are regulation. After regulation, and after each overtime, a tied score starts an overtime of `ot_len`. Otherwise the game is over. |
| K4 | Once the game is over, every call (including `undo`) gives `game_over`. |
| K5 | A rejected call changes nothing, including the clock. |
| C (table) | Stat calls `<name> two/2, three/3, miss two/2, miss three/3, free throw/ft, miss free throw/miss ft, board/rebound, assist, steal, turnover`, plus `foul <name>`, with the effects and events in the table (`2pm 3pm 2pa 3pa ftm fta reb ast stl tov pf`). |
| C-name | `<name>` is a full player name or a unique prefix of 2 or more letters. An exact full name beats a prefix of a longer name. Several prefix matches give `ambiguous_player`. No match, or a 1-letter non-exact prefix, gives `unknown_player`. |
| C1 | Stat calls (including foul) may only name on-court players (`not_on_court`). A fouled-out player gives `fouled_out`, which is checked first. |
| S1 | Each team starts with its first 5 roster players on court (all of them if the team has fewer than 5). |
| S2 | `sub <in> for <out>`: errors are checked in this order: unknown/ambiguous name (either), `fouled_out` (in), `bad_call` (different teams), `not_on_court` (out not on court, or in already on court). Event `sub`, player = in. |
| S3 | A player earns the game-clock seconds that run while they are on court. Players on court at the end of a period earn up to `0:00`. The lineup carries into the next period. |
| S3b | Each accepted call at clock `c` advances time from the previous accepted clock (or the period start) to `c` and credits everyone on court. On a sub at `c`, the player going out earns up to `c` and the player coming in earns from `c`. |
| S4 | `player(name)["sec"]` is total seconds (int). The report shows it as `M:SS`. |
| F1 | A foul adds +1 PF to the player and +1 team foul for the current period. Team fouls reset to 0 at the start of every period (OT included). |
| F2 | A `pf` result has `"bonus": True` if that team's team fouls are now 5 or more, else `False`. Only `pf` results have `bonus`. |
| F3 | The 5th PF fouls the player out: they leave the court at once (no seconds after that clock) and later calls naming them give `fouled_out`. A team may play with fewer than 5. |
| T1 | `timeout <team>`: each team has `timeouts` for the whole game. None left gives `no_timeouts`. Unknown team gives `bad_call`. Result: `player: None`, `event: "timeout"`, `team` (roster spelling), `left` (remaining after this one). |
| U1 | `undo` reverses the most recent accepted, not-yet-undone call of the current period (never `end period`, never `undo`). This covers stats, fouls, team fouls, subs (and the minutes they moved), timeouts and fouled-out state. The clock is not moved back. The resulting state is as if the undone call never happened but time still ran to the current clock. With nothing to undo, it gives `nothing_to_undo`. Undo never crosses `end period`. The undo's own clock is checked (K1, K2) and advances time. Event `undo`, player = the reversed call's player (`None` for a timeout). |
| V1 | Accepted: `{"ok": True, "player": <roster spelling or None>, "event": ev}` plus `bonus` (pf) or `team`/`left` (timeout). `end period` gives `{"ok": True, "player": None, "event": "end_period", "game_over": bool}`. |
| V2 | Rejected: `{"ok": False, "error": code}`. Check order: `game_over`, then grammar (`bad_call`), then clock (`bad_clock`), then names and court rules. |
| Q1 | `player(name)` returns int keys `pts fgm fga 3pm 3pa ftm fta reb ast stl tov pf sec` and bool keys `on_court fouled_out`. Unknown or ambiguous raises `KeyError`. |
| Q2 | `team_score(team)` returns points. Unknown team raises `KeyError`. |
| Q3 | `state()` returns `period` (1-based, OT continues the count), `clock` (last accepted clock this period, else full length), `game_over`, `team_fouls`, `timeouts_left`, and `on_court` (names in roster order), all keyed by roster team names. |
| P1 | Header: `{home} {hs} - {as} {away}`, two spaces, then `Q{n} {clock}`, `OT{k} {clock}`, or `FINAL` / `FINAL (OT)`. |
| P2 | For each team, home first: a team-name line, the column header, player rows (sec > 0 or any stat/foul) sorted by pts desc then roster order, and a `TOTAL` line. One empty line between the two teams. |
| P3 | Fixed column widths: name ljust 10, MIN rjust 5, PTS 3, FG 5, 3P 5, FT 5, REB 3, AST 3, PF 2, with single spaces between. The header is exactly `NAME         MIN PTS    FG    3P    FT REB AST PF`. A fouled-out player's name is cut to 9 characters and gets `*` appended. `TOTAL` has an empty (5-space) MIN. Lines are joined with `\n`, with no trailing newline. |

---

## 2. Design

### Data

- `self.teams: list[str]`, where `[home, away]` uses roster spelling. `self.team_by_lc: dict[str, str]`.
- `self.players: dict[str, P]`, keyed by roster spelling, in insertion (roster) order, home team first.
  `P` is a small mutable record (a dict is fine) with `team`, `idx` (roster index within team) and
  `stats` (dict of the 11 counting keys + `pf`). It also has `sec: int`, `on_court: bool` and `fouled_out: bool`.
- `self.lc_names: dict[str, str]`, lowercased name -> roster spelling.
- Game state: `period` (int, 1-based), `cur_len` (length of the current period in seconds),
  `last_clock: int | None` (seconds; None = no accepted call yet this period),
  `time_pos: int` (seconds left at the last time point; starts at `cur_len` each period),
  `game_over: bool`, `team_fouls: {team: int}`, `timeouts_left: {team: int}`.
- Undo support (per period):
  - `period_snapshot`: deep copy at period start of all player records (stats, sec,
    on_court, fouled_out) and `timeouts_left`. Team fouls at period start are 0, and the time position is
    `cur_len`.
  - `log: list[Event]` of accepted, not-undone undoable calls this period, each
    `(clock_sec, kind, args, result_player)`. Here `kind` is one of `stat`/`foul`/`sub`/`timeout`.
    `undo` and `end period` are not logged.

### Helpers

- `_parse_clock(s) -> int | None` uses the regex `^(0|[1-9][0-9]*):([0-5][0-9])$` against the raw
  string (no strip). It returns `m*60+s`.
- `_fmt(sec) -> "M:SS"` returns `f"{sec//60}:{sec%60:02d}"`.
- `_resolve(token) -> name | error`: lowercase. If it exactly equals a lowercased roster name, return it.
  Otherwise, if `len < 2`, return `unknown_player`. Collect names starting with the token: 0 gives
  `unknown_player`, 1 gives that name, more than 1 gives `ambiguous_player`. Matching runs over both teams and includes bench
  and fouled-out players.
- `_advance(c)`: `delta = time_pos - c` (≥ 0 by K2), and each on-court player gets `sec += delta`.
  Then `time_pos = c`.
- `_apply(event)`: mutate state for one event (no checks). It returns the player and extra result keys.
  - stat: adds the counters from the C table.
  - foul: `pf += 1`, `team_fouls[team] += 1`. If `pf == 5`: `on_court=False`, `fouled_out=True`.
    `bonus = team_fouls[team] >= 5`.
  - sub: `out.on_court=False`, `in.on_court=True`.
  - timeout: `timeouts_left[team] -= 1`.

### Grammar (tokens = `line.lower().split()`, keyword shapes first)

| Tokens | Command |
| --- | --- |
| `["undo"]` | undo |
| `["end","period"]` | end period |
| `["timeout", T]` | timeout T |
| `["sub", A, "for", B]` | sub A for B |
| `["foul", N]` | foul N |
| `[N] + action` | stat, where action is one of: `two`/`2`, `three`/`3`, `miss two`/`miss 2`, `miss three`/`miss 3`, `free throw`/`ft`, `miss free throw`/`miss ft`, `board`/`rebound`, `assist`, `steal`, `turnover` |
| anything else (incl. empty) | `bad_call` |

### `call(line, clock)`: order of checks

1. `game_over` → `game_over`.
2. Parse grammar → `bad_call`.
3. Clock: parse (K1 format), `c <= cur_len`, and if `last_clock is not None`, `c <= last_clock`
   (K2). For `end period`, also `c == 0`. Any failure → `bad_clock`.
4. Names and court rules per command:
   - stat / foul: `_resolve` → `unknown_player`/`ambiguous_player`; `fouled_out`;
     `not on_court` → `not_on_court`.
   - sub: resolve in, then resolve out (first error wins); `in.fouled_out` →
     `fouled_out`; teams differ → `bad_call`; `not out.on_court or in.on_court` →
     `not_on_court`.
   - timeout: team lookup (case-insensitive, exact) → `bad_call`; `left == 0` →
     `no_timeouts`.
   - undo: `log` empty → `nothing_to_undo`.
5. Accept (only now mutate): `_advance(c)`, `last_clock = c`, then:
   - stat/foul/sub/timeout: `_apply`, append to `log`, and build the result.
   - undo: pop the last event. Restore `period_snapshot` (deep copy), set team fouls to 0, set
     `time_pos = cur_len`, and replay each remaining log event: `_advance(ev.clock)`, then `_apply(ev)`.
     Finally `_advance(c)` (this is the undo's own clock). Result player = the popped event's player
     (None for timeout). Replay gives the "as if never made" semantics exactly, because only
     the last event is removed and lineups change only through logged events.
   - end period: (time already advanced to 0). If `period >= periods` and scores tie → start
     an overtime. If `period < periods` → start the next regulation period. Otherwise set `game_over = True` and keep
     `period`, with `last_clock = 0`. Starting a period means: `period += 1`, `cur_len` = `period_len` or `ot_len`,
     `last_clock = None`, `time_pos = cur_len`, team fouls set to 0, `log = []`, and a new snapshot.
     Return `game_over` flag.

### Queries

- `player(name)`: `_resolve` (same prefix rules), error → `KeyError`. Returns a new dict.
- `team_score(team)`: case-insensitive exact team lookup, else `KeyError`. Returns the sum of player pts.
- `state()`: `clock = _fmt(last_clock if last_clock is not None else cur_len)`; copies of dicts;
  `on_court` lists in roster order.
- `report()`: header from P1 (OT index `k = period - periods`; `went_ot = period > periods`),
  then per team the P2/P3 lines. Rows: players with `sec > 0` or any nonzero stat (pf included),
  stable-sorted by `-pts` (roster order is the base order). TOTAL sums all team players.

---

## 3. Ambiguities and decisions

1. **Clock string whitespace** (K1 vs R2). R2 talks about the call line. K1 says "anything
   else" is rejected. Decision: the clock is not stripped, so `" 9:00"` → `bad_clock`.
2. **Leading-zero minutes** (K1 "minutes without padding"). `"09:58"` → `bad_clock`; `"0:07"`
   is valid. Minutes may have several digits (`"10:00"`, `"12:00"` if `period_len` allows).
3. **Unknown team in `timeout`** (T1 `bad_call` vs V2 order). The team name is a *name*, so it is
   checked after the clock: `timeout Nobody` with a bad clock → `bad_clock`. Grammar only checks
   the shape `timeout <word>`.
4. **Sub different teams `bad_call`** (S2 vs V2). Checked at the S2 position (after names and
   `fouled_out`, after the clock), not as grammar.
5. **Sub name errors for both** (S2 "either"). Resolve `<in>` first, then `<out>`. The first error
   wins.
6. **Grammar vs player names that equal call words** (R1/C). Keyword-first shapes (`undo`,
   `end period`, `timeout X`, `sub A for B`, `foul X`) are matched before `<name> <action>`.
7. **Undo repeated** (U1). Each undo removes the reversed call from the log. A second undo
   reverses the next earlier call. There is no redo. Undo is not itself undoable.
8. **Undo result extra keys** (U1/V1). Only `ok`, `player`, `event: "undo"`. No `bonus`,
   `team` or `left`.
9. **Undo of a foul-out** (U1/F3). The player is restored to court with `fouled_out False`, and gets back the
   seconds from the foul clock to now (via replay).
10. **Undo implementation** (U1). Snapshot at period start + replay. This is exact because only
    the last log entry is removed.
11. **state() after game over** (Q3). `period` stays at the last played period, and `clock` is
    `"0:00"` (the last accepted clock was the final `end period`).
12. **`player()` / `team_score()` name rules** (Q1/Q2/R2). `player` uses the same full-or-prefix
    resolution as calls. `team_score` uses case-insensitive exact team names.
13. **Long non-fouled-out names** (P3). They are not truncated (ljust pads only), so the line may be wider.
    Fouled-out names are cut to 9 characters and get `*`.
14. **Report layout** (P2). There is no blank line after the header line. The blank line is only between teams, with none at the
    end. The team-name line is just the roster spelling.
15. **"has any stat or foul"** (P2). Any nonzero counter among pts, fgm, fga, 3pm, 3pa, ftm, fta,
    reb, ast, stl, tov, pf.
16. **TOTAL PF** (P3). The sum of players' personal fouls for the game, not the period's team fouls.
17. **End of regulation/OT decision** (K3). Compare team scores at the moment of `end period`.
    `periods` counts regulation; OT k is period `periods + k`.
18. **Constructor validation** (R1). Raise `ValueError` if the roster does not have exactly 2 teams or
    has duplicate player names ignoring case. This is not otherwise specified and not used by the tests below.
19. **First call of a period** (K2/S3b). Any valid clock. If that call is accepted, the seconds from the
    period start to its clock are credited. A rejected call credits nothing (K5). Only accepted
    calls advance time.

---

## 4. Tests

Unless stated otherwise:
`R = {"Home": ["Ann","Annika","Bo","Cy","Di","Ed","Flo"], "Away": ["Gus","Hal","Ivy","Jo","Kat","Lu","Edna"]}`.
`g = Game(R)` (4 × 600 s, OT 300 s, 4 timeouts). Starters are Home Ann, Annika, Bo, Cy, Di
(bench Ed, Flo) and Away Gus, Hal, Ivy, Jo, Kat (bench Lu, Edna). `OK(p, e)` means
`{"ok": True, "player": p, "event": e}` exactly, and `ERR(x)` means `{"ok": False, "error": x}`.

### Stat calls (C, R2, V1)
1. `call("Ann two","9:50")` → `OK("Ann","2pm")`. `player("Ann")` has pts 2, fgm 1, fga 1, all other counters 0.
2. `call("ann 3","9:50")` → `OK("Ann","3pm")`. Ann pts 3, fgm 1, fga 1, 3pm 1, 3pa 1.
3. `call("ANN miss two","9:50")` → `OK("Ann","2pa")`, and `call("Ann miss 2", ...)` → `2pa`. After both: fga 2, pts 0, fgm 0.
4. `call("Ann miss three","9:50")` → `OK("Ann","3pa")`, and `"Ann miss 3"` → `3pa`. After both: fga 2, 3pa 2, 3pm 0.
5. `call("Ann free throw","9:50")` → `OK("Ann","ftm")`, and `"ann ft"` → `ftm`. pts 2, ftm 2, fta 2.
6. `call("Ann miss free throw","9:50")` → `OK("Ann","fta")`, and `"Ann miss ft"` → `fta`. fta 2, ftm 0.
7. `"Ann board"` → `reb`, `"Ann rebound"` → `reb`, `"Ann assist"` → `ast`, `"Ann steal"` → `stl`,
   `"Ann turnover"` → `tov`. After these: reb 2, ast 1, stl 1, tov 1.
8. `call("  ann    two  ","9:00")` → `OK("Ann","2pm")` (R2 spaces).
9. `call("foul Gus","9:00")` → `{"ok": True, "player": "Gus", "event": "pf", "bonus": False}`. Gus pf 1,
   `state()["team_fouls"] == {"Home": 0, "Away": 1}`.

### Names (C-name)
10. `call("an two","9:00")` → `ERR("ambiguous_player")` (Ann, Annika).
11. `call("a two","9:00")` → `ERR("unknown_player")`. `call("Zed two","9:00")` → `ERR("unknown_player")`.
12. `call("anni two","9:00")` → `OK("Annika","2pm")`. `call("ann two","9:00")` → `OK("Ann","2pm")` (exact beats prefix).
13. `call("ed two","9:00")` → `ERR("not_on_court")` (exact Ed, on the bench, beats prefix of Edna). `call("edn two","9:00")` → `ERR("not_on_court")` (Edna on the bench).

### Grammar and order (V2)
14. `call("Ann dunk","9:00")`, `call("","9:00")`, `call("Ann two extra","9:00")`, `call("two Ann","9:00")`,
    `call("end periods","0:00")`, `call("undo now","9:00")`, `call("sub Ed Ann","9:00")` → each `ERR("bad_call")`.
15. Order: `call("Ann dunk","xx")` → `ERR("bad_call")`. `call("Zed two","xx")` → `ERR("bad_clock")`.
    `call("timeout Nobody","99:99")` → `ERR("bad_clock")`. `call("timeout Nobody","9:00")` → `ERR("bad_call")`.

### Clock (K1, K2, K5)
16. Each of these on a fresh game gives `ERR("bad_clock")` for `"Ann two"`: `"9:5"`, `"09:50"`, `"9:60"`, `"10:01"`, `"abc"`,
    `"-1:00"`, `" 9:00"`, `"9:00:00"`. `"10:00"` → OK, and `"0:00"` → OK.
17. `Ann two @5:00` OK, then `Ann two @5:01` → `ERR("bad_clock")`, then `Ann two @5:00` → OK (equal is fine).
18. K5: `Ann two @5:00`, then `Zed two @3:00` → `unknown_player`. `state()["clock"] == "5:00"`. Then `Ann two @4:00` →
    OK, and the starters have sec 360 (not more).
19. `call("end period","0:01")` → `ERR("bad_clock")`. `call("END   period","0:00")` →
    `{"ok": True, "player": None, "event": "end_period", "game_over": False}`. Then `state()["period"] == 2`,
    `state()["clock"] == "10:00"`, and `call("Ann two","10:00")` → OK (new period, full length).

### Minutes (S1, S3, S3b, S4)
20. `Ann two @9:00`: every starter (10 players) has sec 60. Ed, Flo, Lu, Edna have sec 0, and `on_court` is False for them.
21. `sub Ed for Ann @8:00` → `OK("Ed","sub")`, then `Bo two @7:00`: Ann sec 120, Ed sec 60.
    `state()["on_court"]["Home"] == ["Annika","Bo","Cy","Di","Ed"]` (roster order).
22. Period 1: only `end period @0:00` → all 10 starters have sec 600. Period 2: `Ann two @10:00` → sec still 600.
    Then `Ann two @9:00` → 660 (lineup carried over).
23. Small roster `Game({"A": ["P1","P2","P3"], "B": ["Q1","Q2","Q3","Q4","Q5","Q6"]})`. `state()["on_court"]` is
    `{"A": ["P1","P2","P3"], "B": ["Q1","Q2","Q3","Q4","Q5"]}` (S1, fewer than 5).

### Subs (S2)
24. `sub Zed for Ann` → `unknown_player`. `sub Ed for an` → `ambiguous_player`. `sub Lu for Ann` → `bad_call`.
    `sub Ed for Flo` → `not_on_court`. `sub Bo for Ann` → `not_on_court` (in already on court).
    `sub edn for gus @9:00` → `OK("Edna","sub")`.
25. After Ann fouls out (test 27): `sub Ann for Bo` → `ERR("fouled_out")`, and `sub Ann for Lu` → `ERR("fouled_out")`
    (fouled_out comes before the different-teams `bad_call`). `sub Ed for Ann` → `ERR("not_on_court")` (Ann is no longer on court).

### Fouls (F1–F3, C1)
26. Fouls on Home players Ann, Annika, Bo, Cy at 9:00 each give `bonus: False`. The 5th, `foul Di @9:00`, gives `bonus: True`.
    The 6th, `foul Ann`, gives `bonus: True`. Away team fouls stay 0. After `end period @0:00`: `team_fouls == {"Home":0,"Away":0}`,
    and `foul Ann @9:00` → `bonus: False`.
27. `foul Ann` at 9:00, 8:00, 7:00, 6:00, 5:00. The 5th result is
    `{"ok": True, "player": "Ann", "event": "pf", "bonus": True}`. `player("Ann")` has `on_court False`, `fouled_out True`,
    pf 5, sec 300. Then `Bo two @4:00` → Ann sec still 300, and Home on court is `["Annika","Bo","Cy","Di"]`.
    `Ann two @4:00` → `ERR("fouled_out")`. `foul Ann @4:00` → `ERR("fouled_out")` (C1: fouled_out before not_on_court).

### Timeouts (T1)
28. `timeout home @9:00` → `{"ok": True, "player": None, "event": "timeout", "team": "Home", "left": 3}`. Three more give
    left 2, 1, 0. The 5th → `ERR("no_timeouts")`. `state()["timeouts_left"] == {"Home": 0, "Away": 4}`, and the count is still 0 after
    `end period`.

### Undo (U1)
29. `Ann two @9:00`, then `undo @8:30` → `OK("Ann","undo")`. Ann pts 0, fgm 0, fga 0, sec 90. `state()["clock"] == "8:30"`.
    `Ann two @8:31` → `bad_clock`.
30. `sub Ed for Ann @5:00`, then `undo @3:00` → `OK("Ed","undo")`. Ann sec 420, `on_court True`. Ed sec 0, `on_court False`.
31. Foul Ann ×4 @9:00, then `foul Ann @5:00` (out), then `undo @4:00` → `OK("Ann","undo")`. Ann pf 4, on_court True,
    fouled_out False, sec 360. Home team fouls 4.
32. `timeout Away @9:00`, then `undo @9:00` → `OK(None,"undo")`. `timeouts_left["Away"] == 4`.
33. Fresh game: `undo @10:00` → `ERR("nothing_to_undo")`. `state()["clock"] == "10:00"`.
    `Ann two @9:00`, `end period @0:00`, `undo @10:00` → `ERR("nothing_to_undo")`, and Ann pts still 2.
34. `Ann two @9:00`, `Bo two @8:00`, `undo @8:00` → player Bo, `undo @8:00` → player Ann, `undo @8:00` →
    `nothing_to_undo`. `team_score("Home") == 0`.
35. `Ann two @5:00`, then `undo @6:00` → `ERR("bad_clock")`. Ann pts 2. `call("undo now","5:00")` → `bad_call`.

### Periods, OT, game over (K3, K4)
36. `Game(R, periods=1)`: `Ann two @9:00`, `end period @0:00` → `game_over: True`. Then `call("Ann two","0:00")`,
    `call("garbage","x")` and `call("undo","0:00")` → each `ERR("game_over")`. `state()` is period 1, clock `"0:00"`, game_over True.
37. `Game(R, periods=1)`: `end period @0:00` with 0-0 → `game_over: False`. `state()["period"] == 2`, `clock == "5:00"`.
    `Ann two @5:01` → `bad_clock`. `Ann two @5:00` → OK. `report().split("\n")[0] == "Home 2 - 0 Away  OT1 5:00"`.
    Then `end period @0:00` → `game_over: True`, and the header is `"Home 2 - 0 Away  FINAL (OT)"`.
38. Double OT: `periods=1`, end at 0-0 (OT1), end OT1 at 0-0 → period 3. The header is `"Home 0 - 0 Away  OT2 5:00"`.
    `Ann two @6:00` in OT → `bad_clock`.

### Queries (Q1–Q3)
39. Fresh `state()` ==
    `{"period": 1, "clock": "10:00", "game_over": False, "team_fouls": {"Home": 0, "Away": 0},
    "timeouts_left": {"Home": 4, "Away": 4}, "on_court": {"Home": ["Ann","Annika","Bo","Cy","Di"],
    "Away": ["Gus","Hal","Ivy","Jo","Kat"]}}`.
40. `player("zzz")` and `player("an")` raise `KeyError`. `player("anni")["on_court"] is True`.
    `player("Ann")` has exactly the keys `pts fgm fga 3pm 3pa ftm fta reb ast stl tov pf sec on_court fouled_out`.
    After `Ann three`, `team_score("home") == 3`. `team_score("Nope")` raises `KeyError`.

### Report (P1–P3)
41. `g = Game({"Home": ["Ann","Bo"], "Away": ["Cy"]})`; `ann three @9:00`, `foul cy @8:00`, `bo miss ft @7:30`.
    `report()` == these lines joined by `\n` (no trailing newline):
    ```
    Home 3 - 0 Away  Q1 7:30
    Home
    NAME         MIN PTS    FG    3P    FT REB AST PF
    Ann         2:30   3   1-1   1-1   0-0   0   0  0
    Bo          2:30   0   0-0   0-0   0-1   0   0  0
    TOTAL              3   1-1   1-1   0-1   0   0  0

    Away
    NAME         MIN PTS    FG    3P    FT REB AST PF
    Cy          2:30   0   0-0   0-0   0-0   0   0  1
    TOTAL              0   0-0   0-0   0-0   0   0  1
    ```
42. Sorting: same roster, `bo two @9:00` → the Home rows are Bo (2 pts), then Ann (0 pts, sec 60). With equal points (`ann two` added),
    the order is Ann, then Bo (roster order).
43. A fresh game, then `timeout Home @10:00`: each team block is just the team line, header and `TOTAL` (no player rows, all sec 0).
    The header is `"Home 0 - 0 Away  Q1 10:00"`.
44. `Game({"Home": ["Christopher","Bo"], "Away": ["Cy"]})`: `foul chris` at 9:30 ×4, then `foul chris @9:00`.
    `report()` contains `"Christoph*  1:00   0   0-0   0-0   0-0   0   0  5"`.
    In test 27's game, Ann's row is `"Ann*        5:00   0   0-0   0-0   0-0   0   0  5"`.
45. FINAL without OT: `Game({"Home":["Ann","Bo"],"Away":["Cy"]}, periods=1)`, `ann two @9:00`, `end period @0:00` →
    the first line is `"Home 2 - 0 Away  FINAL"`.
