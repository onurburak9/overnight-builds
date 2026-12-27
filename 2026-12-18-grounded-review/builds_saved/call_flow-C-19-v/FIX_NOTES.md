# Fix notes for call_flow.py (against SPEC.md and REVIEW.md)

Checks run: `python3 -m pytest -q` passes 19 tests: the earlier engineer's 9 tests unchanged, plus 10
new tests in `test_call_flow.py`, one or more for each fix. Every case in the review was rerun. A
30,000-log random fuzz of messy logs and odd parameters raised no exceptions, and every outcome it
returned was a valid one. The brief's worked example still matches byte for byte.

| # | Finding | Decision | What changed / why |
|---|---|---|---|
| 1 | A spoken PIN collects every number in the sentence | **Fixed** | Speech is split into runs of digits (`_digit_runs`). The attempt is a run of exactly PIN length, the last one if there are several. "oh"/"o" count as 0 only inside a run that has a real digit, and a leading "oh" is dropped when that leaves a PIN-length run. Multi-digit tokens ("1234") and number words ("twelve thirty four") are read too. |
| 2 | A spoken PIN given in parts counts as wrong attempts | **Fixed** | Spoken and keyed digits now share one buffer, so short runs wait for the rest (spoken or keyed). Silence clears the buffer, as it did for keys. |
| 3 | "Three wrong PINs" depends on `max_retries` | **Fixed** | Wrong PINs have their own three-strike counter and re-prompt with `retry_verify`. They no longer push toward the `front_desk` hand-off, which is for silence and no-match only. Each re-prompt still counts in `retries`, as the original test expects. |
| 4 | Silence after `hours` ends the call | **Fixed** | Followed the brief's general rule: silence after the `hours` prompt is handled like a no-match there, so it re-prompts with `retry_menu` and hands off after `max_retries`. A "no" or "that's all" still ends with `goodbye` and the outcome `completed`. |
| 5 | No `front_desk` fallback when the failed transfer was already to `front_desk` | **Rejected** | Ambiguous. I read "try front_desk once" as the single fallback leg. If `front_desk` itself failed, that leg has been tried, so the call gives up with `transfer_failed`. |
| 6 | A machine detected only by its beep gets the human flow | **Fixed** | A beep during detection sets `amd: machine` and goes straight to the voicemail (or to `voicemail_skipped`). |
| 7 | A late AMD result is ignored; `unknown` is treated as human | **Partly fixed** | `unknown` still greets: the call can't wait forever, and speaking first is the safe default. New: after an `unknown` greeting, before the caller has said or keyed anything, a beep or a late `amd: machine` switches the call to the voicemail flow. A late `human` just updates `amd`. |
| 8 | Low-confidence speech while listening is ignored | **Fixed** | Low-confidence speech still never interrupts a prompt or counts as a person during detection. While the agent is listening, it is now a no-match and re-prompts, as an unrecognised answer is in VoiceXML-style systems. |
| 9 | Fillers are dropped even as answers; filler list wider than the brief's | **Rejected** | "uh"/"ok" are the brief's examples, and um/hmm/mm are fillers of the same kind. A bare "ok" after `hours` is an acknowledgement, not a clear yes. With fix 4, silence after it now re-prompts instead of ending the call. |
| 10 | Some prompts can't be talked over | **Rejected** | `transfer_notice`, `goodbye`, `transfer_failed` and `voicemail` are announcements with no listening step after them, so speech during them has nothing to answer. The voicemail plays to a machine. Interrupts are still recorded for every prompt that asks a question. |
| 11 | Menu speech matching is naive | **Fixed** | A negator ("not", "never", "don't", any "...n't") cancels the next option mentioned. A specific option outranks "agent" ("a person for billing" goes to billing). Otherwise the first option mentioned wins. A bare spoken option number ("one", "press 0") picks that key. |
| 12 | Hangup during voicemail or the beep wait gives `abandoned` | **Rejected** | Ambiguous. The other end hung up before the voicemail finished. `voicemail_left` would overstate what happened, and `abandoned` with `hung_up_by: caller` is accurate. |
| 13 | The `transfer` step starts only at the transfer action | **Fixed** | The `transfer` step now starts at `transfer_notice`, the same way `vm` starts at the machine verdict. The brief's example steps are unchanged. |
| 14 | A late transfer status goes to the fallback queue | **Rejected** | Once the first leg has timed out, the agent has dropped it, so a status that arrives later belongs to the leg in progress. The log has no leg id to say otherwise. |
| 15 | Error-code choices | **Rejected (kept)** | These are reasonable, documented choices: parse errors before `after_end`, a non-string `digit` and a null `conf` are `bad_field`, equal times are in order, and rejected lines are dropped. |
| 16 | "Speaks first" is loose | **Partly fixed** | Empty or punctuation-only text during detection no longer marks the call human. A lone "uh" still does, because a person said it. |
| 17 | A curly apostrophe isn't understood | **Fixed** | Text is normalised (’ ‘ ʼ become ') before matching. |
| 18 | Action times keep the log's number type | **Fixed** | Event times are cast to float, so actions, interrupts and `ended_at` are floats (`1.0`, as in the brief). |
| 19 | Summary layout edge cases | **Partly fixed** | The time column widens to fit times of 100 s or more, and the header widens with it. The brief's 6-wide layout is unchanged otherwise. Kept as before: no `errors:` section when there are no errors, and no trailing newline (the brief shows neither case). |
| 20 | Bad parameters crash | **Fixed** | A parameter that can't be read as a number, or isn't finite, falls back to its default, and negative durations are clamped to 0. A PIN with no digits is kept as is, so no attempt can match it. Failing closed is safer than silently using "1234". |

Extra crash found while testing: a huge integer `t` (such as `1` followed by 400 zeros) raised
`OverflowError` in `math.isfinite`. It is now `bad_t`, and there is a test for it.

Change to the earlier engineer's tests: none were wrong. I added tests and didn't edit any.
