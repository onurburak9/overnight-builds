# Fix notes

## Finding 1: silence after `hours` ends the call instead of re-prompting -> FIXED

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

`hours` is one of the prompts SPEC.md lists. The code waits for an answer after it: it starts the
`no_input` timer, and a no-match at that step re-prompts. But when the silence timer ran out, the
code said `goodbye` and ended the call as `completed`. That breaks the quoted sentence, and it also
handled silence and no-match differently at the same step.

The change is in `_Call.fire`, branch `no_input` / `anything_else`. Silence now calls
`fail(t, "menu")`, as a no-match there already did. The result is `retry_menu`, and after
`max_retries` re-prompts, a handoff to `front_desk`. The module docstring now says the same.
Nothing else changed: "no" after `hours` still says goodbye (`completed`), "yes" still replays the
menu, and an option still acts on it.

On the review's repro (end at 30): `hours` 2.0, `retry_menu` 9.0, `retry_menu` 16.0,
`transfer_notice` 23.0, transfer `front_desk` 25.0, then `incomplete` at the end of the log.
Retries: 2.

New test: `test_silence_after_hours_reprompts` in test_call_flow.py.

## Open questions (spec silent): not changed

None of the items under "Open questions (spec silent)" in REVIEW.md were touched. The code keeps
the behaviour it already had for each of them.

## Checks run

- `python3 -m pytest -q test_call_flow.py`: 8 passed (the 7 earlier tests and the new one).
  `test_example` still matches the SPEC.md summary layout exactly.
- Ran the review repro and the "no" after `hours` path by hand.
- 20,000 random messy logs through `run_call` and `summary`: no crash.
