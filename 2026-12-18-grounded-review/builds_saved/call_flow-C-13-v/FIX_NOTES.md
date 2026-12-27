# Fix notes for REVIEW.md

Each finding was judged against SPEC.md. Fixed findings have a regression test in `test_call_flow.py`, using the reviewer's input where one was given.

| # | Finding | Verdict | Why / what changed |
|---|---|---|---|
| 1 | Huge int crashes | **Fixed** | The brief says "never crash". `_is_number` now catches `OverflowError`, so a huge `t` gives `bad_t` and a huge `conf` gives `bad_field`. |
| 2 | Stray transfer moves the clock | **Fixed** | A rejected line should have no effect. The stray check now runs on a deepcopy of the call state, so only accepted lines run timers. |
| 3 | Result at the moment of placement is called stray | **Fixed** | A transfer placed at t can get its result at t. Before a `transfer` event, a `notice_done` timer due at exactly t now fires first (`advance_for_transfer`). Other timers keep the strict rule (see 13). |
| 4 | No fallback when front_desk itself failed | Rejected (spec gap) | I read "try front_desk once" as a fallback to front_desk. Calling the same queue straight back after it failed is not a fallback. The Decision in the code stays. |
| 5 | Late AMD verdict dropped | Rejected | The brief says to wait "up to amd_timeout". After that the call has moved on, so a later verdict doesn't count. None of the error codes fits it. |
| 6 | Retry limit per step | Rejected (spec gap) | The count is kept per step, of failed tries in a row. It resets only after valid input moves the call to a new step. Without input, the call always hands off after max_retries re-prompts. `retries` in the result is the call's total. |
| 7 | Repeated fillers interrupt | **Fixed** | An utterance made only of filler words ("uh uh", "um, okay", "ok ok") is now ignored, as the brief asks for "uh"/"ok". |
| 8 | "yes thanks" ends the call | **Fixed** | "thanks" is no longer a "no" word. A yes with no no goes to the menu. A no, or thanks alone ("thank you"), ends the call. |
| 9 | Spoken PIN issues | Partly fixed | "oh" now counts as 0 when the rest of the utterance is digits ("oh one two three"). Rejected: buffering a spoken PIN across utterances and "twelve thirty four". A spoken utterance is one complete answer, while keys arrive one at a time and are buffered. |
| 10 | Talk-over on non-listening prompts | Rejected | Barge-in applies to the prompts that wait for input. A transfer notice, a goodbye or a voicemail doesn't ask for anything. |
| 11 | Voicemail edges | Partly fixed | A beep heard before the machine verdict is now remembered, and the voicemail starts at the verdict. Kept: no beep still leaves the message (Decision); a hang-up mid-message is `abandoned`; with voicemail off, steps are `["detect"]`. |
| 12 | Any first input counts as human | Partly fixed | Speech below `min_conf` during detection is now treated as noise, not as proof of a human. Kept: DTMF and fillers count as human (a machine doesn't press keys). Speech before the greeting isn't treated as a PIN. |
| 13 | Timing at a deadline | Rejected (documented) | The rule is that input arriving exactly at a deadline arrived in time. `end` fires timers due at its instant, because the log covers that moment. Without this, a voicemail ending as the log ends would read `incomplete`. |
| 14 | Validation choices | Partly fixed | Spoken menu keys ("one", "press 1") now pick that option when no menu word matched. Kept strict: an int `digit`, `A`-`D`, and a string `t`. A malformed line after end stays `bad_json`, the more specific code. Events after an in-log hang-up are ignored. |
| 15 | Summary layout | Partly fixed | The time column widens for every row and the header when a time needs more than 6 characters. The spec example is still byte-for-byte the same. Non-dict actions are skipped. Kept: no `errors:` header when there are no errors, and no queue shown on `transfer_failed`. |

## Checks run
- `python3 -m pytest -q`: 14 passed (5 original, 9 new). The original tests needed no change.
- Fuzzed 20,000 random messy logs with varied parameters: no exceptions, and every outcome was in the brief's list.
- Re-ran the reviewer's inputs for findings 1, 2, 3, 7, 8, 11 and 12. Each now behaves as listed above.
