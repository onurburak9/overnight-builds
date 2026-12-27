# Fix notes: call_flow.py against SPEC.md and REVIEW.md

Each review finding was checked against the brief. Three are fixed. The rest are rejected: in each
of those the code already follows a reading the brief allows, and changing it would contradict
another clause or just swap one guess for another.

| # | Finding | Decision | Why |
|---|---|---|---|
| 1 | `stray_transfer` not reported after the call ended | **fixed** | The brief lists the code for a transfer result with nothing pending. Once the call has finished (agent hung up, transfer answered, caller hung up), nothing can be pending, so a later `transfer` line now gets `stray_transfer`. This also covers a transfer line that arrives after the agent's own hang-up timer fired. Other event types after the finish are still ignored with no error, because no code fits them. |
| 2 | Wrong PIN not counted as a retry | rejected | The brief gives wrong PINs their own rule: "three wrong PINs end the call". If wrong PINs used the `max_retries` budget, the default `max_retries=2` would hand off to `front_desk` before a third PIN could be tried, so that rule could never fire. `retries` stays the count of silence and no-match re-prompts, the counter that `max_retries` limits. |
| 3 | A failed `front_desk` transfer is not retried | rejected | "Try `front_desk` once" reads as a fallback to the front desk. If `front_desk` itself just failed, calling the same queue again is not a fallback. The code gives up and plays `transfer_failed`. |
| 4 | Spoken PIN split over two utterances | rejected | A recognised utterance is a whole caller turn, so a spoken PIN is judged per turn. Keyed digits arrive one per event, which is why only they are buffered. Buffering spoken fragments would mix leftover digits into the next attempt. The existing test that counts "one two" as a wrong PIN stays. |
| 5 | No beep within `beep_timeout` still leaves the voicemail | rejected | "Wait for the beep (up to `beep_timeout`) and leave a voicemail" caps the wait. It does not cancel the message. Many machines give no detectable beep, and the code only skips the voicemail when `leave_voicemail` is off. |
| 6 | Caller hang-up outcomes | rejected | `no_answer` means nobody picked up (no `connect`). After a connect, a caller hang-up is `abandoned`, unless a closing prompt was already playing. In that case the result that prompt was ending on stands (voicemail started, goodbye after a completed call), with `hung_up_by: caller`. This is consistent and matches the outcome list. |
| 7 | Low-confidence speech after a prompt is a no-match | rejected | The brief says low-confidence speech "shouldn't interrupt", which is about barge-in. Once the prompt is over, an utterance the agent could not understand is a no-match, and the brief says to re-prompt on no match. Filler stays ignored because it is not an answer at all. |
| 8 | Error-code precedence | rejected | The brief sets no order. Format checks (`bad_json`, `bad_t`, `bad_type`, `bad_field`) come first, then sequence checks (`after_end`, `out_of_order`, `before_connect`, `dup_connect`). A line that cannot be parsed has no reliable time or type to judge its sequence by. |
| 9 | `max_retries` per step, not per call | rejected | Each step has its own question, so each gets its own retry budget, which is the usual IVR behaviour. The brief's "after `max_retries` re-prompts" fits both readings. |
| 10 | Detection: any `user` event counts as a human | **partly fixed** | An empty utterance (no words) or one below `min_conf` during detection is now ignored, so noise does not decide the call is human, and the AMD timer keeps running. This matches how low-confidence speech is treated everywhere else. Real words, filler such as "uh" included, still count as the person speaking first. Words said before the PIN is asked for are not used as a PIN, and DTMF during detection still means a human. Both are kept. |
| 11 | Barge-in only on prompts that listen | rejected | Talking over `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail` has nothing to act on: the agent is not taking input, so no prompt is cut short and no interrupt is recorded. |
| 12 | Menu matching edge cases | rejected | The brief maps the options to keys (1, 2, 3, 0). Spoken words match keywords. Negation handling and spoken key numbers go beyond the brief and could misroute calls. |
| 13 | No-match after `hours` leads to the menu | rejected | There is no "retry anything else" prompt, so the re-prompt is `retry_menu`, and the caller is back at the menu, where menu rules apply. |
| 14 | Unverified callers can be handed off | rejected | This follows the generic clause: after `max_retries` re-prompts, hand off to `front_desk`. The brief makes no exception for the verify step. |
| 15 | Late `amd` / `beep` ignored silently | rejected | The brief has no error code for them, and they do not change the call. |
| 16 | Exceptions recorded as `bad_field` against valid lines | **fixed** | Odd parameter values, such as `amd_timeout=None`, `no_input="x"`, `max_retries=None` or `pin=None`, now fall back to the documented defaults in `run_call`. A bad setting no longer shows up as an error on a valid log line. The catch-all stays as a last guard so the replay never crashes. |
| 17 | `summary` layout details | rejected | The column widths copy the example (`%6s`). Widening the column for long calls would change the header line. The `errors:` section is printed only when there are errors, because the count is already on the stats line. `-> queue` is shown only for `transferred`, the one outcome with a target. Stripping trailing spaces on `hangup` rows is cosmetic. |

## Checks run

- `python -m pytest -q tests`: 12 passed. That is the 9 original tests, unchanged, plus 3 new
  ones for the stray transfer after the finish, noise during detection, and bad parameters.
- The spec example still matches the expected summary byte for byte.
- Random-log fuzzing, 8,000 logs:
  - no crash;
  - every outcome is in the allowed list;
  - no exception is raised by valid-format logs.
