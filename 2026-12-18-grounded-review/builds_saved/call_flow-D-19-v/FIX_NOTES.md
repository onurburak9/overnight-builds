# Fix notes

Each REVIEW.md finding was reproduced before it was changed. All four quote a sentence of SPEC.md that the code really contradicted, so all four are fixed. "Open questions (spec silent)" is left as it was.

| # | Finding | Verdict | Why / what changed |
|---|---------|---------|--------------------|
| 1 | Crash on an `amd` `result` or `transfer` `status` that is an array or object | **fixed** | Contradicts "never crash; record bad lines". A new `_one_of` helper requires a string before the set lookup. Such lines now get `bad_field`. |
| 2 | Crash on a very large integer `t` or `conf` | **fixed** | Same sentence. `_num` now catches `OverflowError` and treats the value as not a number. A huge `t` gets `bad_t`; a huge `conf` gets `bad_field`. |
| 3 | Silence after `hours` ends the call | **fixed** | Contradicts "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries` re-prompts, hand off to `front_desk`." Silence in `anything_else` now takes the same path the code already used for a no-match there (`_else_no_match`): `retry_menu`, counted in `retries`, then a hand-off to `front_desk` once the re-prompts run out. The step retry reset stays as it was (it is an open question). |
| 4 | Speech over `transfer_notice`, `goodbye` or `transfer_failed` is not an interrupt | **fixed, voicemail part rejected** | Contradicts "Prompts last `prompt_len`; the caller can talk over them, but "uh" / "ok" or low-confidence speech shouldn't interrupt." Confident, non-filler speech during these three prompts now records `{"t", "prompt"}`. The prompt stops, and what it led to (the transfer, or the hang-up) happens at that moment. The speech is not used as an answer, because these prompts ask nothing and the spec does not say what an answer there would mean. **`voicemail` stays non-interruptible.** It is played to a machine, there is no caller, and it lasts `vm_len`, not `prompt_len`, so the quoted sentence does not settle it. DTMF over these prompts is also unchanged, because the sentence is about talking. |

## My calls where the spec is silent

- After an interrupt on a prompt that asks nothing, the agent goes straight on to that prompt's next step. The other option was to let the prompt play to its end and only record the interrupt. I chose the first because every other interrupt in the code also stops the prompt.
- A huge integer that a float cannot hold is not a valid number, so it gets the same codes as any other non-number.

## Checks run

- `python3 -m pytest -q`: 14 passed. These are the earlier engineer's 9 tests, unchanged, plus 5 new regression tests: one for each finding, and one for fillers and low-confidence speech over the notice and goodbye prompts.
- Random fuzz with `run_call` and `summary` on 30,000 logs, using mixed types, huge ints, arrays, objects and bad JSON: no crash.
- The SPEC.md summary example is still reproduced exactly (`test_example_summary`).
