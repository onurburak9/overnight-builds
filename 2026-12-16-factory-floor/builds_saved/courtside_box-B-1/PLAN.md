# PLAN: courtside_box (spec T1)

Module: `courtside_box.py`, Python 3 stdlib only. Class `BoxScore`.

## 1. Clauses

| Id | Restatement |
| --- | --- |
| R1 | `roster` maps team name -> list of player names; player names are unique across teams. |
| R2 | Call words and player names match case-insensitively; extra whitespace is ignored. |
| C1 | `<name> two` / `<name> 2`: +2 pts, +1 fgm, +1 fga; event `2pm`. |
| C2 | `<name> three` / `<name> 3`: +3 pts, +1 fgm, +1 fga, +1 3pm, +1 3pa; event `3pm`. |
| C3 | `<name> miss two/2`: +1 fga, event `2pa`; `<name> miss three/3`: +1 fga, +1 3pa, event `3pa`. |
| C4 | `<name> free throw` / `ft`: +1 pts, +1 ftm, +1 fta, event `ftm`; `<name> miss free throw` / `miss ft`: +1 fta, event `fta`. |
| C5 | `board`/`rebound` -> reb; `assist`/`dime` -> ast; `steal` -> stl; `block` -> blk; `turnover`/`to` -> tov. Events `reb ast stl blk tov`. |
| C6 | `foul <name>` or `<name> foul`: +1 pf; event `pf`. |
| C7 | `<name> and one` / `and 1`: +3 pts, +1 fgm, +1 fga, +1 ftm, +1 fta; event `and1`. |
| C8 | `undo`: reverse the most recent box-changing call still on the stack; repeatable back to the start. |
| C9 | `sub <in> for <out>`: substitution, rules in P3; event `sub`. |
| N1 | A name may be a unique prefix of >= 2 letters; 0 matches -> `unknown_player`, >1 -> `ambiguous_player`; an exact full name beats prefixes of longer names. |
| N2 | Player names are one word. |
| V1 | Accepted -> `{"ok": True, "player": <roster spelling>, "event": <event>}`; for undo, player of the reversed call (sub: the player who came in); for sub, the player coming in. |
| V2 | Rejected -> `{"ok": False, "error": <code>}`; codes `unknown_player`, `ambiguous_player`, `bad_call` (incl. empty), `nothing_to_undo`, `not_on_court`, `fouled_out`. Rejected calls change nothing and are not undoable. |
| P1 | Each team starts with its first 5 roster players on court (all if <= 5). |
| P2 | Only on-court players get stats/fouls; bench player named -> `not_on_court`. |
| P3 | Sub: in must be on bench, out on court, same team; different teams -> `bad_call`; out not on court or in already on court -> `not_on_court`. |
| P4 | 5th foul is accepted, then player leaves court and is fouled out; later calls naming them -> `fouled_out` (incl. `sub <them> for X`). Undoing the 5th foul restores court + clears fouled-out. |
| Q1 | `player(name)` (full name or valid prefix) -> dict of int `pts fgm fga 3pm 3pa ftm fta reb ast stl blk tov pf` + bool `on_court`; unknown/ambiguous -> `KeyError`. |
| Q2 | `team_score(team)` -> team's points; team name case-insensitive; unknown -> `KeyError`. |

## 2. Design

### Data structures
- `self._teams: dict[str, str]` lowercase team name -> roster team spelling.
- `self._team_of: dict[str, str]` player roster spelling -> team spelling.
- `self._players: list[str]` all player roster spellings (in roster order).
- `self._lower: dict[str, str]` lowercase name -> roster spelling.
- `self._stats: dict[str, dict[str, int]]` per player, 13 int keys all 0 initially.
- `self._on_court: set[str]` initialised per P1 (`names[:5]` per team).
- `self._fouled_out: set[str]`.
- `self._history: list[tuple]` undo stack of accepted, box-changing calls. Entry kinds:
  - `("stat", player, event, deltas: dict[str,int], fouled_out_now: bool)`
  - `("sub", in_player, out_player)`
- Event table (constant): event -> deltas dict, e.g. `"2pm": {"pts":2,"fgm":1,"fga":1}`,
  `"and1": {"pts":3,"fgm":1,"fga":1,"ftm":1,"fta":1}`, `"pf": {"pf":1}`.

### Parsing (tokens = `line.lower().split()`)
Match by shape; `N` = the name token:
- `[]` -> bad_call
- `["undo"]` -> undo
- `["sub", IN, "for", OUT]` -> sub
- `["foul", N]` -> pf (checked before the generic `[N, word]` shape)
- `[N, w]` with w in: `two|2` -> 2pm, `three|3` -> 3pm, `ft` -> ftm, `board|rebound` -> reb,
  `assist|dime` -> ast, `steal` -> stl, `block` -> blk, `turnover|to` -> tov, `foul` -> pf
- `[N, "free", "throw"]` -> ftm; `[N, "and", "one"|"1"]` -> and1;
  `[N, "miss", "two"|"2"]` -> 2pa; `[N, "miss", "three"|"3"]` -> 3pa; `[N, "miss", "ft"]` -> fta
- `[N, "miss", "free", "throw"]` -> fta
- anything else -> bad_call

### Name resolution `_resolve(tok) -> (player | None, error | None)`
1. `tok` (lowercased) equals a full name -> that player.
2. `len(tok) < 2` -> `unknown_player`.
3. Candidates = all roster players (both teams, on court, bench and fouled out) whose lowercase
   name starts with `tok`. 0 -> `unknown_player`, 1 -> it, >1 -> `ambiguous_player`.

### Order of checks in `call`
1. Parse shape. No match -> `bad_call` (grammar is checked before any name lookup).
2. `undo`: empty history -> `nothing_to_undo`; else pop and reverse (see below).
3. Stat/foul call: resolve name (unknown/ambiguous) -> fouled_out? -> `fouled_out`
   -> not on court? -> `not_on_court` -> apply deltas; if event is `pf` and pf becomes 5:
   remove from court, add to fouled_out, record `fouled_out_now=True`. Push history.
4. Sub: resolve IN, then OUT (first error wins) -> IN fouled out -> `fouled_out` -> teams differ
   -> `bad_call` -> OUT not on court -> `not_on_court` -> IN on court -> `not_on_court`
   -> move OUT to bench, IN to court, push `("sub", in, out)`.
5. Return the V1 dict.

### Undo
- `stat` entry: subtract deltas; if `fouled_out_now`: discard from fouled_out, add to on_court.
  Return `{"ok": True, "player": player, "event": "undo"}`.
- `sub` entry: remove IN from court, put OUT back on court. Return player = IN.
- Undo entries are never pushed; `undo` is not itself undoable.

### Queries
- `player(name)`: `_resolve(name.strip().lower())` (also any inner whitespace removed via split;
  more than one word -> KeyError); error -> `raise KeyError(name)`; return a copy of the stats dict
  plus `on_court`.
- `team_score(team)`: lookup `team.strip().lower()` in `_teams`, else KeyError; sum `pts` of that
  team's players.

## 3. Ambiguities and decisions

1. (N1) One-letter token that is not an exact name: `unknown_player` (it is not a valid prefix, so
   it matches "no player"). One-letter exact names (e.g. roster "J") still resolve.
2. (N1, P2, P4) Prefix candidates include every roster player regardless of court/bench/
   fouled-out state. So "ma" stays ambiguous between Maya (on court) and Max (bench).
3. (N1) Prefix matching runs across both teams.
4. (V2, P2, P4) Precedence: `bad_call` (grammar) > `unknown_player`/`ambiguous_player` >
   `fouled_out` > `not_on_court`. A fouled-out player is off court but gets `fouled_out`.
5. (P3, P4) Sub precedence: resolve in, then out > in fouled out (`fouled_out`) > different teams
   (`bad_call`) > out not on court (`not_on_court`) > in on court (`not_on_court`).
6. (P4) A fouled-out player named as `<out>` gets `not_on_court` (they are off court; the spec
   exempts that position from `fouled_out`).
7. (C9/P3) `sub kai for kai`: same team, out on court, in on court -> `not_on_court`.
8. (C8) Undo pops a stack: repeated undos walk back through accepted calls; rejected calls and
   undos are never on the stack. Undo with extra words (`undo 2`) -> `bad_call`.
9. (C8, P4) Undoing a non-5th foul or any stat does not check court state. Undoing the 5th foul
   puts the player straight back on court. Because undo is strictly LIFO, any sub made after the
   foul-out is undone first, so this never puts more than 5 on court. No court-size cap is
   enforced and no sub is ever forced after a foul-out (team may play with 4).
10. (P4) Fouled-out player still counts in `team_score` and `player()` (`on_court: False`).
11. (R2) Whitespace = any whitespace (`str.split()`); leading/trailing ignored; tabs allowed.
12. (C6) `foul <name>` is tried before `<name> foul`; `foul foul` would name "foul" either way.
13. (V1) The returned `"player"` is always the roster spelling, never the caller's text.
14. (Q2) Team name is stripped of surrounding whitespace, then compared case-insensitively.
15. (Q1) `player("")`, a 1-letter non-exact prefix or a multi-word string -> `KeyError`.
16. (R1) Names are assumed unique case-insensitively; no validation of the roster is done.
17. (C3/C4) Numeric forms only for the listed words: `miss 2`, `miss 3`, `and 1`. `free throw`
    requires both words; `free` alone, `ft throw`, `miss` alone -> `bad_call`.
18. (P4) Only `pf` events can foul a player out; fouls are capped naturally at 5 because further
    calls are rejected.

## 4. Test list

Roster for all tests unless stated:
`R = {"Home": ["Kai", "Maya", "Jo", "Jordan", "Max", "Ben"], "Away": ["Sam", "Lee", "Tess", "Uma", "Vic", "Wes"]}`
Initially on court: Kai, Maya, Jo, Jordan, Max / Sam, Lee, Tess, Uma, Vic. Bench: Ben, Wes.
`b = BoxScore(R)` fresh for each test. `Z` = all-zero stats.

| # | Clause(s) | Steps | Expected |
| --- | --- | --- | --- |
| 1 | C1 V1 | `b.call("Kai two")` | `{"ok": True, "player": "Kai", "event": "2pm"}`; `b.player("Kai")` pts 2, fgm 1, fga 1, others 0 |
| 2 | C1 R2 | `b.call("  KAI   2 ")` | `{"ok": True, "player": "Kai", "event": "2pm"}` |
| 3 | C2 | `b.call("sam three")` | `{"ok": True, "player": "Sam", "event": "3pm"}`; Sam pts 3, fgm 1, fga 1, 3pm 1, 3pa 1 |
| 4 | C2 | `b.call("sam 3")` | event `3pm`; `b.team_score("Away") == 3` |
| 5 | C3 | `b.call("kai miss two")` | `{"ok": True, "player": "Kai", "event": "2pa"}`; Kai fga 1, pts 0, fgm 0, 3pa 0 |
| 6 | C3 | `b.call("kai miss 3")` | event `3pa`; Kai fga 1, 3pa 1, 3pm 0, pts 0 |
| 7 | C4 | `b.call("lee free throw")` | `{"ok": True, "player": "Lee", "event": "ftm"}`; Lee pts 1, ftm 1, fta 1 |
| 8 | C4 | `b.call("lee ft")` then `b.call("lee miss ft")` then `b.call("lee miss free throw")` | events `ftm`, `fta`, `fta`; Lee pts 1, ftm 1, fta 3 |
| 9 | C5 | `kai board`, `kai rebound`, `kai assist`, `kai dime`, `kai steal`, `kai block`, `kai turnover`, `kai to` | events `reb reb ast ast stl blk tov tov`; Kai reb 2, ast 2, stl 1, blk 1, tov 2, pts 0 |
| 10 | C6 | `b.call("foul jo")`, `b.call("Jo foul")` | both `{"ok": True, "player": "Jo", "event": "pf"}`; Jo pf 2, on_court True |
| 11 | C7 | `b.call("maya and one")` | `{"ok": True, "player": "Maya", "event": "and1"}`; Maya pts 3, fgm 1, fga 1, ftm 1, fta 1, 3pm 0, 3pa 0 |
| 12 | C7 | `b.call("maya and 1")` | event `and1`; `b.team_score("home") == 3` |
| 13 | N1 | `b.call("may two")` | `{"ok": True, "player": "Maya", "event": "2pm"}` |
| 14 | N1 | `b.call("ma two")` | `{"ok": False, "error": "ambiguous_player"}` (Maya, Max; Max on court) |
| 15 | N1 | `b.call("jo two")` | player `Jo` (exact beats prefix of Jordan); `b.call("jor two")` -> player `Jordan` |
| 16 | N1 | `b.call("k two")` | `{"ok": False, "error": "unknown_player"}` |
| 17 | N1 | `b.call("zed two")` | `{"ok": False, "error": "unknown_player"}` |
| 18 | N1 | `b.call("kaiz two")` | `{"ok": False, "error": "unknown_player"}` |
| 19 | V2 | `b.call("")` and `b.call("   ")` | both `{"ok": False, "error": "bad_call"}` |
| 20 | V2 | `b.call("kai dunk")`, `b.call("kai")`, `b.call("kai miss")`, `b.call("kai free")`, `b.call("kai and two")` | each `{"ok": False, "error": "bad_call"}` |
| 21 | V2 order | `b.call("zed dunk")` | `{"ok": False, "error": "bad_call"}` (grammar before name) |
| 22 | V2 | `b.call("ma two")` then `b.call("undo")` | second: `{"ok": False, "error": "nothing_to_undo"}` (rejected call not undoable) |
| 23 | C8 | `b.call("undo")` on fresh box | `{"ok": False, "error": "nothing_to_undo"}` |
| 24 | C8 V1 | `kai two`, `sam three`, `undo`, `undo`, `undo` | 3rd: `{"ok": True, "player": "Sam", "event": "undo"}`; 4th: `{"ok": True, "player": "Kai", "event": "undo"}`; 5th: `nothing_to_undo`; Kai and Sam stats all 0 |
| 25 | C8 | `maya and one`, `UNDO` | `{"ok": True, "player": "Maya", "event": "undo"}`; Maya stats all 0; `team_score("Home") == 0` |
| 26 | C8 | `b.call("undo now")` | `{"ok": False, "error": "bad_call"}` |
| 27 | P1 | fresh box | `player("Max")["on_court"] is True`, `player("Ben")["on_court"] is False`, `player("Wes")["on_court"] is False` |
| 28 | P1 | `BoxScore({"A": ["X1", "X2", "X3"], "B": ["Y1"]})` | all four players on_court True; `call("x1 two")` ok |
| 29 | P2 | `b.call("ben two")` | `{"ok": False, "error": "not_on_court"}`; Ben stats all 0 |
| 30 | P2 C6 | `b.call("foul wes")` | `{"ok": False, "error": "not_on_court"}` |
| 31 | C9 V1 | `b.call("sub ben for kai")` | `{"ok": True, "player": "Ben", "event": "sub"}`; Ben on_court True, Kai False; `call("kai two")` -> not_on_court; `call("ben two")` ok |
| 32 | C9 R2 N1 | `b.call("SUB  be FOR  kai")` | `{"ok": True, "player": "Ben", "event": "sub"}` |
| 33 | P3 | `b.call("sub wes for kai")` | `{"ok": False, "error": "bad_call"}` (different teams) |
| 34 | P3 | `b.call("sub maya for kai")` | `{"ok": False, "error": "not_on_court"}` (in already on court) |
| 35 | P3 | `sub ben for kai`, then `b.call("sub max for kai")` | second: `{"ok": False, "error": "not_on_court"}` (out not on court) |
| 36 | P3 N1 | `b.call("sub ma for kai")`; `b.call("sub ben for zed")` | `ambiguous_player`; `unknown_player` |
| 37 | P3 | `b.call("sub ben kai")`, `b.call("sub ben for")`, `b.call("sub for kai")` | each `bad_call` |
| 38 | P3 | `b.call("sub kai for kai")` | `{"ok": False, "error": "not_on_court"}` |
| 39 | C8 C9 | `sub ben for kai`, `undo` | `{"ok": True, "player": "Ben", "event": "undo"}`; Kai on_court True, Ben False |
| 40 | P4 | `foul jo` x4 | each ok, Jo pf 4, on_court True |
| 41 | P4 | `foul jo` x5 | 5th `{"ok": True, "player": "Jo", "event": "pf"}`; Jo pf 5, on_court False |
| 42 | P4 | after #41: `jo two`, `foul jo`, `jo board` | each `{"ok": False, "error": "fouled_out"}`; Jo pf stays 5 |
| 43 | P4 P3 | after #41: `b.call("sub jo for kai")` | `{"ok": False, "error": "fouled_out"}` |
| 44 | P4 P3 | after #41: `b.call("sub ben for jo")` | `{"ok": False, "error": "not_on_court"}` |
| 45 | P4 C8 | after #41: `undo` | `{"ok": True, "player": "Jo", "event": "undo"}`; Jo pf 4, on_court True; `jo two` ok |
| 46 | P4 C8 | after #41: `undo`, `undo` | Jo pf 3, on_court True |
| 47 | P4 N1 | after #41: `b.call("jo two")` with exact name; `b.call("jor two")` | `fouled_out`; Jordan ok (Jordan unaffected) |
| 48 | P4 P3 | after #41: `sub ben for kai`, then `undo`, `undo` | undo1 player `Ben` (sub reversed), undo2 player `Jo`; Kai, Maya, Jo, Jordan, Max on court, Ben on bench |
| 48b | P4 C8 decision 9 | after #41: `sub ben for kai`, then `b.call("kai two")` -> `not_on_court`; there is no way to undo the foul without first undoing the sub (stack order), so the 6-on-court case is unreachable by design; assert Home on-court count stays <= 5 through any undo sequence of #48 | as stated |
| 49 | V2 | `kai two`, `ben two` (rejected), `undo` | undo returns player `Kai`; Kai pts 0 |
| 50 | Q1 | `b.player("MAY")` | dict with exactly keys `pts fgm fga 3pm 3pa ftm fta reb ast stl blk tov pf on_court`, ints 0, `on_court` True |
| 51 | Q1 | `b.player("ma")`, `b.player("zed")`, `b.player("k")`, `b.player("")` | each raises `KeyError` |
| 52 | Q1 | `b.player("jo")` after `jordan two` | Jo pts 0 (exact Jo returned) |
| 53 | Q2 | `kai two`, `jo three`, `maya ft`, `sam two` | `team_score("Home") == 6`, `team_score("HOME") == 6`, `team_score("away") == 2` |
| 54 | Q2 | `b.team_score("Visitors")` | raises `KeyError` |
| 55 | Q2 P4 | after #41 with `jo three` before the 5th foul | `team_score("Home") == 3` (fouled-out points still count) |
| 56 | V2 | `b.call("ben two")` | state unchanged: `player("Ben")` all zero, `team_score("Home") == 0` |
| 57 | R2 | `b.call("\tkai\tsteal\n")` | `{"ok": True, "player": "Kai", "event": "stl"}` |
| 58 | C5 V1 | event strings: `kai miss two`->`2pa`, `kai miss three`->`3pa`, `kai miss ft`->`fta` | exactly those strings |
