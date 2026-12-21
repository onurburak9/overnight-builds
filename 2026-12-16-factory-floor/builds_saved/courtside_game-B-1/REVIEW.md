# REVIEW: courtside_game.py against SPEC.md (M1)

I went through the spec clause by clause. Findings are listed most severe first. Each one has a
concrete input, and I ran the inputs marked "verified" against the module. I did not change any code.

## Definite deviations

1. **K1: a clock with a trailing newline is accepted (verified).** `_CLOCK_RE` uses `$`, and in
   Python `$` also matches just before a final `\n`. Input: `Game(r).call("Al two", "9:58\n")` returns
   `{"ok": True, ...}` and `state()["clock"]` becomes `"9:58"`. The spec says "Anything else ... is
   rejected with `bad_clock`". Using `\Z` or `re.fullmatch` would fix it.

## Possible deviations (the spec is ambiguous or silent)

2. **R2/C: a player name that is also a keyword gets parsed as a keyword (verified).** The parser
   checks `sub`, `foul` and `timeout` (and `end period` and `undo`) before it treats the first token
   as a player name. With roster players `Sub`, `Foul` and `Timeout` on court:
   - `call("sub two", "9:00")` returns `bad_call`, though it should be `2pm` for Sub.
   - `call("timeout two", "9:00")` returns `bad_call`, though it should be `2pm` for Timeout.
   - `call("foul two", "9:00")` returns `unknown_player`. The code reads it as a foul on "two"
     instead of a two for Foul.
   A prefix gets around this (`"ti two"` works). R1 doesn't forbid such names, so a two-token line
   whose second token is a stat word is ambiguous. The spec should either reserve these words or
   prefer the stat reading.

3. **T1/V2: the order of the `timeout <unknown team>` check (verified).** An unknown team is reported
   only after the clock check. `call("timeout Nobody", "99:99")` returns `bad_clock`. If an unknown
   team counts as "grammar" under V2 (T1 calls it `bad_call`), the result should be `bad_call`. If it
   counts as a name check, the code is right. The spec doesn't say which.

4. **R1: team names that differ only in case.** `team_by_lc` is built from lowercased team names, so
   with roster `{"Home": [...], "HOME": [...]}` the second team overwrites the first. Then
   `timeout home` and `team_score("Home")` both resolve to `HOME`, and the home team can never call a
   timeout. The spec requires player names to be unique case-insensitively but says nothing about
   team names. The code doesn't reject this roster.

5. **K1/R2: spaces around the clock.** `call("Al two", " 8:00")` returns `bad_clock` (verified). R2's
   "extra spaces are ignored" names only call words, player names and team names, so this is
   probably correct, but the spec doesn't say.

6. **R2: whitespace other than spaces.** `line.split()` also splits on tabs and newlines, so
   `"Al\ttwo"` parses as a valid call (verified; it reached the court check). The spec only mentions
   spaces. This is more lenient than the spec and probably harmless.

7. **P3: names longer than 10 characters that are not fouled out.** `ljust(10)` doesn't truncate, so
   a name like `Christopher` pushes every later column in that row to the right. The spec says only
   fouled-out names are cut (to 9 characters plus `*`), so the code follows the spec literally, but
   the table won't line up.

8. **K3: `periods=0`.** Period 1 then uses `ot_len`, and the report labels it `OT1`. For
   `Game({"A":["P1"],"B":["Q1"]}, periods=0)`, `state()["clock"]` is `"5:00"` (verified). The spec
   doesn't define this case.

9. **R2: case-insensitive matching uses `str.lower()`, not `casefold()`.** Names such as `Straße` and
   `STRASSE` count as different players. This is an edge case and only matters for non-ASCII names.

## Checked and found to match the spec

These match: the order of the error checks (game_over, then grammar, then clock, then names/court);
K2 (equal clocks allowed, and the first call of a period is free); the `end period` clock check and
the overtime logic; K4 and K5; name resolution (an exact name beats a prefix, a 1-letter prefix is
unknown, multiple matches are ambiguous); C1 (fouled_out is checked before not_on_court); the S2
error order; minutes per S3/S3b, including subs and foul-outs at clock c; the F1–F3 bonus key and
foul-outs; T1 results; U1 undo (replaying from the period snapshot gives the spec's sub-at-5:00 /
undo-at-3:00 example; verified that 7:00 goes back to the player who went out); repeated undos stop
at `end period`; and the Q1–Q3 shapes. The P1–P3 header line exactly matches the spec string
(verified).
