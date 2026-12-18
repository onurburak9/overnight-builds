# FIX_NOTES

| # | Finding | Decision | Why |
|---|---------|----------|-----|
| 1 | K1: clock `"9:58\n"` accepted | **Fixed** | K1 says anything else is `bad_clock`. Regex now used with `fullmatch` (no `^`/`$`). |
| 2 | Player names that are keywords (`Sub`, `Timeout`, `Foul`) | **Partly fixed** | A keyword line that doesn't fit its own grammar now falls back to the stat reading: `sub two` and `timeout two` (no team "two") are stat calls for Sub/Timeout. `foul two` stays a foul call: it fits `foul <name>` exactly, and both readings are valid grammar, so the explicit command wins. |
| 3 | `timeout <unknown team>` checked after the clock | **Fixed** | V2 lists `bad_call` as the grammar step, before the clock, and T1 gives an unknown team `bad_call`. The team is now resolved during parsing, so `timeout Nobody` at `99:99` gives `bad_call`. (S2's different-team `bad_call` is explicitly ordered after names, so it is left alone.) |
| 4 | Team names differing only in case | **Fixed** | Matching is case-insensitive (R2), so such a roster can't be addressed. The constructor now raises `ValueError`, as it already does for duplicate player names. |
| 5 | Spaces around the clock rejected | Rejected | R2 covers call words and names only; K1 defines the exact clock format. |
| 6 | Tabs/newlines split call words | Rejected | Lenient and harmless; no spec input breaks. |
| 7 | Long names that aren't fouled out are not truncated | Rejected | P3 says to truncate only fouled-out names, and the code does exactly that. |
| 8 | `periods=0` | Rejected | Not defined by the spec. The current behaviour (straight to OT length) is consistent. |
| 9 | `lower()` vs `casefold()` | **Fixed** | `casefold()` is used everywhere names, teams and call words are matched. No change for ASCII. |

Ran: `pytest -q test_visible.py`, 91 passed. Also checked each fixed case by hand. The visible tests needed no changes.
