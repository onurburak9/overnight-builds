# Fix notes for REVIEW.md

Each review finding was checked against SPEC.md. Every fix has a regression test in
`test_call_flow.py`: 20 tests now, all passing. A 30,000-log random fuzz of `run_call` and `summary`
ran with no crash.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | A huge int `t`/`conf` raises OverflowError; `run_call(5)` raises TypeError | **Fixed** | The spec says "never crash". `_is_number` now catches OverflowError, so these give `bad_t`/`bad_field`. A non-iterable `lines` is replayed as an empty log (`no_answer`). |
| 2 | A transfer status at exactly the transfer deadline is credited to front_desk | **Fixed (tie only)** | A status at the deadline is now credited to the leg that is ringing. This matches "up to" and the other tie rules, where an event at the deadline beats the timeout. A status at the moment `transfer_notice` ends still starts the transfer first, so it counts. A status that arrives *after* the timeout stays with front_desk: the agent has already moved on, and the spec gives transfer events no target field. |
| 3 | A lone "oh" at the menu reads as key 0 | **Fixed** | A lone "oh"/"o" is now filler: it causes no barge-in and no re-prompt. Inside a run of digits it still reads as zero ("one two oh four"). |
| 4 | The verify step can play more than `max_retries` re-prompts | **Fixed** | The spec says "after `max_retries` re-prompts, hand off". Wrong-PIN re-prompts now count toward the step's limit. A wrong PIN (fewer than 3) still always re-prompts, because the spec gives three tries. |
| 5 | Silence after `hours` ends the call without a re-prompt | **Fixed** | The spec's silence rule has no exception. `anything_else` now re-prompts (`retry_menu`, the only retry prompt) and hands off to front_desk after `max_retries`, like the other steps. An explicit "no"/"that's all" still ends the call as `completed`. |
| 6 | "one please" / "press 2" don't match | **Fixed** | A single spoken key surrounded only by wrapper words (press, option, number, please, …) now counts as that key. |
| 7 | "close my account" plays hours; negation is ignored; "billion"/"Billy" match billing | **Fixed, except negation** | "close"/"closing" together with "account" now means cancel. Billing words are an explicit list (bill, bills, billing, billed, pay, …) instead of a prefix match. Negation ("don't want to cancel") is rejected: the spec asks for keyword routing, not language understanding. |
| 8 | A voicemail cut off by a hangup is still `voicemail_left` | **Fixed** | A hangup before the voicemail has played for `vm_len` is now `abandoned`. A hangup at or after the end is still `voicemail_left`. |
| 9 | Filler or low-confidence speech in detect counts as human | **Fixed** | This follows the spec's rule that filler and low-confidence speech is not a turn. In detect, that speech is now ignored, and AMD or the timeout decides. |
| 10 | When the beep never comes, the voicemail is left anyway | **Rejected** | "Wait for the beep (up to `beep_timeout`) and leave a voicemail" reads as leaving it once the wait is over. No outcome exists for "no beep". |
| 11 | A failed front_desk transfer is not retried | **Rejected** | "Try front_desk once before giving up" reads as a fallback. When front_desk was the target, it has already been tried once. |
| 12 | Talking over non-input prompts is ignored | **Rejected** | Only prompts that wait for an answer have anything to interrupt *for*. Recording an interrupt that changes nothing would overstate what happened. |
| 13a | DTMF A–D give `bad_field` | **Fixed** | They are real DTMF tones, so they are now valid. At an input step they count as no-match. |
| 13b | A UTF-8 BOM loses the first line | **Fixed** | A leading BOM is now stripped. |
| 13c | A malformed line after `end` is reported as `bad_json` | **Rejected** | The spec sets no order between codes. Content errors are reported before position errors, consistently. |
| 13d | Lines after a caller hangup are ignored silently | **Rejected** | The spec has no code for them. Transfers there still get `stray_transfer`. |
| 13e | A spoken PIN needs exactly 4 digits; mixed keyed and spoken digits are not supported | **Rejected** | This is a reasonable reading of "4-digit PIN (spoken or keyed)". |
| 13f | "yes that's all" is a no-match | **Fixed** | "thats" is no longer a no-word. Closing phrases (that's all / that's it / nothing else / all set / I'm good / I'm done) now end the call. |
| 14a | Times of 100 s or more misalign the `t` column | **Fixed** | The column is at least 6 wide and widens to fit the longest time. The spec's sample is unchanged. |
| 14b/c | No `errors:` section when there are no errors; `amd` None prints as `-` | **Rejected** | The spec doesn't show these cases. The header already shows `errors: 0`. |

The existing tests needed no changes. Tie rules are now documented in `_Call._due`.
