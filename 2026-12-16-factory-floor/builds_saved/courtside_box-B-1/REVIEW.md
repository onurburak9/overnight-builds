# REVIEW: courtside_box.py against SPEC.md (T1)

Reviewed clause by clause. No clear-cut violation of a stated clause was found in normal use;
the items below are divergences in edge cases or places where the spec is ambiguous and the code
picked one reading. Most severe first. Inputs marked "(ran)" were executed against the module.

## 1. Player named "Foul" (or a name prefixed by "foul") is parsed as `foul <name>` — C5/C6, N1
`_parse` checks `tokens[0] == "foul"` with two tokens before trying `<name> <event>`.
Roster `{"Home": ["Kai","Maya","Jo","Jordan","Foul","Zed"], ...}`:
`call("Foul to")` returns `{"ok": False, "error": "unknown_player"}` (ran), instead of a
turnover for Foul. Likewise `call("foul two")` is read as "foul on player 'two'". Spec does not
forbid such names (N2 only says one word), so the grammar is ambiguous; the code always prefers
the `foul <name>` reading even when `<name> <event>` would succeed. Same class of issue, less
likely: players named "Sub" or "Undo" (`call("undo")` is always the undo command).

## 2. Error precedence in `sub` is not what P4 states — P3/P4/V2
P4: any call naming a fouled-out player as `<in>` is rejected with `fouled_out`, "including
`sub <them> for X`". The code resolves `<out>` before checking fouled-out, so after Kai fouls
out, `call("sub kai for zz")` returns `unknown_player` (ran), not `fouled_out`. Also, if `<out>`
is ambiguous, `ambiguous_player` wins. Spec gives no precedence order, so this is debatable.
Conversely `sub kai for sam` (different teams) returns `fouled_out` (ran), not `bad_call`;
this matches P4's wording but P3 alone would say `bad_call`.

## 3. Precedence between `bad_call` (teams) and `not_on_court` in `sub` — P3
Team mismatch is checked before court state, so a cross-team sub where `<out>` is also on the
bench returns `bad_call`. Spec lists both outcomes without ordering; reasonable, but untested
reading.

## 4. Player names that collide case-insensitively — R1/R2
R1 only says names are unique, not unique ignoring case. Roster `{"H": ["Kai","kai2","KAI"]}`:
`_lower` is overwritten, so `"Kai"` is unreachable; `call("kai two")` credits `KAI` (ran) and
`player("Kai")` returns KAI's line. A roster with `"Kai"` and `"kai"` makes one player silently
unaddressable. The module does not reject such a roster.

## 5. Team names that collide case-insensitively, or have inner extra spaces — Q2/R2
`_teams` is keyed by `team.lower()`, so roster teams `"Home"` and `"home"` collapse: the first
team's points are never reported by `team_score`. Also `team_score` only strips outer spaces:
with team `"Home Team"`, `team_score("home  team")` raises `KeyError` (ran). R2's "extra spaces
are ignored" is stated for call words and player names, so this is probably allowed, but it is
inconsistent with `player()`, which tolerates surrounding spaces.

## 6. Punctuation in spoken transcripts — R2/V2
`call("maya two.")` -> `bad_call`; `call("kai, two")` -> `unknown_player` (both ran). The spec
does not mention punctuation, so this is likely correct, but speech-to-text output commonly
carries it.

## 7. "At least 2 letters" is checked as 2 characters — N1
`_resolve` uses `len(tok) < 2`, counting any character. A prefix such as `"m."` or `"k1"` is
treated as a 2-letter prefix. Only matters for non-letter names; minor.

## 8. Case folding uses `str.lower()`, not `casefold()` — R2
`"STRASSE"` vs a roster name `"Straße"` do not match. Minor, non-ASCII only.

## 9. Non-string input — V2
`call(None)` raises `AttributeError` instead of returning `bad_call`. Spec types `line: str`,
so this is out of contract.

## Clauses checked with no divergence found
R1, C1-C7 (all aliases incl. `miss ft`, `miss free throw`, `and 1`, `to`, `dime`, `board`),
C8 (stack undo, repeatable, `nothing_to_undo`, rejected calls not recorded, undo of sub returns
the player who came in), N1 exact-over-prefix (`jo` -> Jo with Jordan present, ran), single
letter prefix rejected (`j 2` -> `unknown_player`, ran), V1 return shapes and roster spelling,
P1, P2, P4 foul-out on 5th foul and restore on undo (ran), Q1 keys/types and `KeyError`.
