# FIX_NOTES: courtside_box.py vs REVIEW.md

1. Player named "Foul" parsed as `foul <name>` -- FIXED (narrowly). The `foul <name>` reading
   is still preferred (C6), but when its target does not resolve and the second word is a
   one-word event and "foul" resolves to a player, the call is read as `<name> <event>`
   ("Foul to" -> turnover for Foul). `undo` / `sub ... for ...` stay keywords (grammar wins).
2. `sub` error precedence vs P4 -- FIXED. A fouled-out `<in>` is now checked right after `<in>`
   resolves, before `<out>`, so `sub <fouled-out> for <anything>` is `fouled_out` as P4 says.
   Cross-team with fouled-out `<in>` stays `fouled_out` (P4's explicit wording). Test added.
3. `bad_call` vs `not_on_court` order in sub -- REJECTED. Spec gives no order; team check first
   is a reasonable reading and matches P3's listing order. No change.
4. Case-colliding player names -- REJECTED. R2 makes matching case-insensitive, so R1's
   uniqueness must mean unique ignoring case; such a roster is out of contract.
5. Team names -- PARTLY FIXED. `team_score` (and the team index) now collapse inner whitespace,
   consistent with R2. Teams that differ only in case: rejected, out of contract (same as 4).
6. Punctuation -- REJECTED. Not in the grammar; V2 says non-matching lines are `bad_call`.
7. "2 letters" counted as 2 characters -- REJECTED. Roster names may contain digits (e.g. "P2");
   counting characters is the sensible reading.
8. `lower()` vs `casefold()` -- FIXED. All case folding uses `casefold()`; harmless for ASCII.
9. `call(None)` raises -- REJECTED. Signature is `line: str`; out of contract.

Ran: `pytest -q test_visible.py` -> 86 passed.
