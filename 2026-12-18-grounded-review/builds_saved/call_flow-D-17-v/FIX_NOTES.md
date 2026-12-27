# Fix notes

| # | Finding | Verdict | Why / change |
|---|---|---|---|
| 1 | Int too large for a float in `t` or `conf` crashes `run_call` | **Fixed** | SPEC: "Logs are messy: never crash; record bad lines as `(line_number, code)`". `_num()` now catches `OverflowError` and returns False, so the line is recorded as `bad_t` (for `t`) or `bad_field` (for `conf`) and the run goes on. |
| 2 | List or object as `amd.result` / `transfer.status` crashes `run_call` | **Fixed** | Same sentence. `_validate()` now checks the value is a string before the set lookup, so these lines get `bad_field`. |
| 3 | Silence after the `hours` prompt ends the call instead of re-prompting | **Fixed** | SPEC: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries` re-prompts, hand off to `front_desk`." The sentence has no exception for the `anything_else` step, and a no-match in that step already re-prompted. Silence there now goes through the same `no_match()` path: `retry_menu`, counted in `retries`, hand-off to `front_desk` after `max_retries`. A spoken "no"/"that's all" still ends the call as `completed`. |

Open questions (spec silent) in REVIEW.md: left as they are, no behaviour changed.

## Checks run

- `python3 -m pytest -q test_call_flow.py`: 13 passed (10 original tests unchanged, 3 new ones for the findings above, including the reviewer's exact inputs).
- Random fuzz of 20,000 messy logs (wrong types, huge ints, NaN, lists/dicts in every field, out-of-order times) through `run_call` + `summary`: no crash.
