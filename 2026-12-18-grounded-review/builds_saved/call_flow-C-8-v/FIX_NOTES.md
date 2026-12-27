# Fix notes for REVIEW.md

Checked every finding against SPEC.md. The changes are in `call_flow.py`, and each fix has a regression
test at the end of `test_call_flow.py`. Result: 15 tests pass (the 7 original, unchanged, plus 8 new).
I also ran 20,000 random messy logs through `run_call` and `summary`, and none of them crashed.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | A huge int `t` or `conf` crashes the module | **Fixed** | The spec says "never crash". `_is_num` now catches `OverflowError`, so these lines give `bad_t` / `bad_field`. |
| 2 | A lone "oh" counts as key 0 and transfers the caller | **Fixed** | "oh" is now a filler, so it doesn't barge in or act (the same as "uh"/"ok"). "oh"/"o" count as 0 only next to other digits ("one two three oh"). A bare key 0 needs "0" or "zero". |
| 3 | Wrong-PIN re-prompts bypass `max_retries` | **Fixed** | A wrong PIN other than the third now goes through `no_match`, so it uses the same retry counter. A step never gets more than `max_retries` re-prompts, and `retries` agrees with the cap. With the default cap of 2, three wrong PINs still end the call as `verify_failed`. With a smaller cap, the caller is handed off to front_desk first. The cap is still per step and resets when the caller moves on, which is my reading of an unclear spec. |
| 4 | A spoken PIN split over two utterances counts as two wrong PINs | **Fixed** | The spec says "spoken or keyed". A spoken part-PIN now joins the keyed digits and waits for the rest. An utterance holding a whole PIN's worth of digits is checked on its own, so "I have 2 accounts" followed by "1234" verifies. A partial entry still counts as a wrong PIN when the caller goes silent or presses #, which is unchanged and matches the keypad. |
| 5 | "yes thanks" counts as no, and "thank you" isn't recognised | **Fixed** | "thanks" is no longer a no-word. Now a clear no or a closing phrase ends the call, a yes without a no goes back to the menu, and "thanks"/"thank you" on its own ends the call. Mixed answers like "yeah no" re-prompt. Phrases now match whole words. |
| 6 | Silence after `hours` ends the call | **Fixed** | The spec's rule is general: on silence after a prompt, re-prompt. Silence at `anything_else` now re-prompts (`retry_menu`) the same way a no-match does, and the max_retries hand-off follows. |
| 7 | A failed `front_desk` transfer is never retried | **Rejected** | I read "try front_desk once before giving up" as front_desk being the one fallback. If the failed transfer already went to front_desk, the fallback has been tried, and another call to the same busy queue isn't a different try. |
| 8 | Low-confidence speech after a prompt uses up a retry | **Rejected** | The spec only says such speech mustn't interrupt, and the code does that. After a prompt has ended, treating low-confidence speech as a no-match is the standard IVR behaviour. |
| 9 | Closing outcomes are set when the prompt starts, but voicemail's only when it ends | **Rejected (kept, documented)** | These differ on purpose. `goodbye` and `transfer_failed` announce a decision already made, so the outcome stands even if the log ends or the caller hangs up during them. A voicemail is only left once it has played in full. A log that ends mid-message gives `incomplete`, and a hangup mid-message gives `abandoned`. |
| 10 | Speech before AMD only marks the call human, and a filler counts | **Rejected** | The spec says that if the person speaks first, they're human, and a filler is speech. The filler rule is about interrupting prompts. A PIN said before the agent asked for it is not used. |
| 11 | "option two" / "press 1" aren't understood; "someone about my bill" goes to the agent | **Fixed** | A single key with carrier words ("option", "press", "number", "please"…) now counts as that key. When an utterance names a topic and also asks for a person, the topic wins (billing > cancel > hours > agent). "I have 2 accounts" is still a no-match. |
| 12 | A leading UTF-8 BOM gives `bad_json` | **Fixed** | Messy logs: a BOM is now stripped before parsing. |
| 12 | int `digit` gives `bad_field` | Rejected | The field is a key character, and the log has the wrong type, so a strict error is right. |
| 12 | `end` before `connect` isn't an error | Rejected | An empty call that just ends is `no_answer`, not a bad line. |
| 12 | Events after the agent hangs up are dropped silently | Rejected | None of the spec's codes fits. `after_end` is for lines after `end`. |
| 12 | `voicemail_skipped` still records the step `vm` | Rejected | The call did reach the voicemail branch, and the decision to skip was made there. |
| 12 | `errors:` is always printed; times ≥ 100 shift the columns | Rejected | Printing it always keeps the layout fixed. The spec's layout has 6-character times, and longer ones overflow as in printf. |
| 12 | `abandoned` during detect; precedence of `bad_t` | Rejected | The reviewer agreed these are reasonable, and nothing in the spec says otherwise. |
