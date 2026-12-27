# Fix notes: call_flow.py vs SPEC.md / REVIEW.md

## Findings

1. **Huge integer in `t` / `conf` crashes `run_call`** -> **fixed.**
   SPEC: "Logs are messy: never crash; record bad lines as `(line_number, code)`".
   `_is_num` now returns False when `math.isfinite` raises `OverflowError`, so such a `t` is
   recorded as `bad_t` and such a `conf` as `bad_field` (the codes the review expected).

2. **Filler-only mixes ("uh, ok", "ok ok", "uh... okay") interrupt and count as a no-match** ->
   **fixed.** SPEC: "the caller can talk over them, but "uh" / "ok" or low-confidence speech
   shouldn't interrupt." New `_is_filler` accepts an utterance that splits fully into `FILLERS`
   entries (multi-word entries like "uh huh" still match). Such speech is handled exactly like a
   single filler today: ignored during and after a prompt. Speech with a real word in it
   ("uh one two three four") still interrupts. The filler word list itself is unchanged.

3. **Silence after the hours answer hangs up instead of re-prompting** -> **fixed.**
   SPEC: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
   re-prompts, hand off to `front_desk`." `hours` is a listening prompt in the code (silence timer,
   barge-ins), and the spec makes no exception for it. Silence now goes through the same path as a
   no-match after hours (`_else_no_match`): `retry_menu`, counted in `retries`, hand-off to
   `front_desk` once `max_retries` is used. I reused the code's existing no-match path rather than
   inventing a new prompt; the retry count carry-over stays as it was (open question).

## Open questions

Left as they are, per instructions (front_desk re-try, per-question retries, wrong PINs vs
retries, PIN parsing, AMD-deciding input, timer boundaries, hang-up outcomes, error precedence,
non-list input, summary without errors, etc.).

## Checks run

- `python3 -m pytest -q`: 15 passed (9 original in `test_call_flow.py`, 6 new in `test_fixes.py`
  covering the review's example inputs for all three findings).
- 20,000 random fuzzed logs (including 400-digit ints in every field): no crash.
- The spec's summary example still matches exactly (`test_example`).
