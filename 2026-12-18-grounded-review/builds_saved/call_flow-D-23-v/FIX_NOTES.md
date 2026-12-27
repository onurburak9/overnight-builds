# Fix notes: call_flow.py vs REVIEW.md

Only findings that quote a SPEC.md sentence the code contradicts were changed. Everything under
"Open questions (spec silent)" was left as it was.

## Finding 1: speech before the detector answers -> FIXED

SPEC: "after connect, wait for the answering-machine detector (up to `amd_timeout`; if the person
speaks first, they're human)."

The code dropped fillers and low-confidence speech during detection, so a caller who said "uh"
(or "hello" at conf 0.3) before a `machine` result got a voicemail. The spec's filler and
low-confidence carve-out covers only interrupting prompts ("the caller can talk over them, but
... shouldn't interrupt"), and no prompt plays during detection. Now any `user` event in the
detect step means `amd` = "human" and starts `greet_verify`. Keyed input during detection and
empty speech (open questions) behave as before.

## Finding 2: silence after `hours` -> FIXED

SPEC: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

The code listens after `hours` (it starts a no-input timer), but on silence it said `goodbye` and
hung up. Silence now goes through the same path as no match: `retry_menu` up to `max_retries`,
then a hand-off to `front_desk`. Spoken replies to `anything_else` ("no thanks" -> goodbye, "yes"
-> menu) are the code's own choices, which the review lists as open, so they were not changed.

## Finding 3: oversized integers recorded as `bad_json` -> FIXED

SPEC: "record bad lines as `(line_number, code)` with codes `bad_json`, `bad_t`, `bad_type`,
`bad_field`, ..."

A valid JSON line with a 400-digit integer `t`, `conf` or `digit` raised `OverflowError` in
`math.isfinite`, and the catch-all handler logged it as `bad_json`. `_num` now catches the overflow
and returns False, so a huge `t` is `bad_t` and a huge field is `bad_field`, the same as `1e400`.

## Checks run

- Existing tests: `pytest -q tests` (10 tests) passed before and after the changes.
- New `tests/test_fixes.py` (4 tests): each review example, plus "no thanks" after hours still
  ending `completed`, and an oversized `digit`. All 14 pass.
- An ad-hoc fuzz of 20,000 random logs (huge ints, bad fields, random times, varied
  `max_retries` and `leave_voicemail`) ran `run_call` and `summary` with no exception.
- The SPEC summary example still matches exactly (`test_spec_example`).

The module docstring was updated for the AMD and hours rules. Note: before editing I briefly
copied call_flow.py to /tmp as a backup and deleted it at once, unread. No other file outside
this folder was touched.
