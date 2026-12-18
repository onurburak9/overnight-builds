# Fix notes: turn_replay

## Contradictions

1. "O.K." counted as a real utterance (interrupt) -> **fixed**.
   SPEC.md: "If the user talks over the agent for long enough, or says something real (not just
   "yeah" / "ok"), count an interrupt." "O.K." is "ok" spelled with dots, but `_is_real` split it
   into `o` + `k` and counted it as real speech. Fix: `_is_real` now joins dotted single-letter
   spellings (`O.K.`, `o.k`) into one word before the backchannel check. Other text is split
   exactly as before (e.g. "U.S.A." -> "usa", still real; "ok.ok" -> "ok ok", still backchannel).
   Test added: `test_dotted_ok_is_backchannel_not_interrupt` (the review's log with "ok",
   "O.K." and "stop").

## Open questions (spec silent)

All left unchanged as instructed: overlap starter, backchannel word list, interrupts with no
replied turn, error codes for huge numbers, config ordering rule, error precedence/line
numbering, turns with no transcript, late transcripts, tool time attribution, overlap boundary,
report details, report() on malformed input.

## Checks run

- `python3 -m pytest -q`: 9 passed (8 original + 1 new).
- Review's repro: "O.K." now gives `interrupts == []`, same as "ok".
- `_is_real` spot checks on edge strings ("...", "a..b", "1.2.3", non-ASCII, long input): no crash.
