# Fix notes for call_flow.py

Each REVIEW.md finding, checked against SPEC.md. "Fixed" findings have a regression test
(`test_r<N>_...` in test_call_flow.py). The brief's sample summary still matches exactly.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | Huge int crashes `_num` | **Fixed** | The spec says "never crash". `_num` now converts with `float()` inside try/except, so a huge `t` is `bad_t` and a huge `conf` is `bad_field`. |
| 2 | A filler word in front of real input drops the input | **Fixed** | The spec only says fillers shouldn't *interrupt*. An utterance with any digit is no longer filler. In the menu, filler tokens are removed before the single-digit check ("okay 2" = cancel). |
| 3 | Spoken PIN parsing turns words into digits | **Fixed** | Digits are now read as runs of consecutive digit tokens. "o" is no longer a digit word, and a leading "oh" before a 4-digit run is dropped. A PIN is accepted only when exactly one run has the PIN's length (len(pin), 4 by default). Anything else ("one moment please", "123", "1234 5") is a no-match (re-prompt, counted toward max_retries), not a wrong PIN. "Ask for their 4-digit PIN" reads as: a non-4-digit answer isn't a PIN attempt. DTMF `#` with a short buffer is unchanged (still a wrong PIN, because keying and submitting is an attempt). |
| 4 | A stray event makes time run backwards | **Fixed** | `last_t` now moves forward before the `stray_transfer` check. Later earlier-timed lines are `out_of_order`, and actions stay in time order (fuzz-checked over 3,000 random logs). |
| 5 | A lone "oh" in the menu transfers to an agent | **Fixed** | "oh" is now a filler, so it doesn't barge in and doesn't pick 0. "zero" still means agent. |
| 6 | First keyword wins in menu phrases | **Fixed** | Specific intents (billing, cancel, hours) now win over a generic ask for a person ("talk to someone about my bill" = billing). "close/closing/closed" with "account" = cancel. "when do you close" is still hours. The spec gives no phrase list, so this is a judgment call. |
| 7 | Hang-ups on the voicemail path are reported as `abandoned` | **Partly fixed** | A hang-up while the voicemail plays is now `voicemail_left` (by caller), because the message was being recorded. A hang-up before the beep stays `abandoned`: nothing was left, and the spec has no better outcome for it. |
| 8 | "Anything else?" yes/no handling | **Partly fixed** | "thank you", "I'm good", "not really" (also "fine", "all set") now end the call as `completed`. Yes-words are checked first, so "yes thanks" goes back to the menu. **Rejected:** silence after `hours` still uses the generic rule (re-prompt, then front_desk), because the spec says that for silence after a prompt with no exception. Bare "ok"/"okay" stays a filler there too. The `retry_menu` re-prompt is kept, because the spec has no other prompt for it. |
| 9 | Low-confidence speech is ignored, not a no-match | **Fixed** | While a prompt plays, it's still ignored and not a barge-in, as the spec says. After the prompt ends, it's a no-match and re-prompts at once (as VoiceXML treats a result below the confidence threshold). |
| 10 | Wrong PINs not counted in `retries` | **Fixed** | Each `retry_verify` after a wrong PIN now adds to `retries` (three wrong PINs = 2). Wrong PINs still don't count toward the `max_retries` hand-off, because the separate three-strikes rule covers them. |
| 11 | Filler or low-confidence speech before AMD marks the call human | **Rejected** | The spec says it literally: "if the person speaks first, they're human". |
| 12 | Silence during verify hands off unverified | **Rejected** | This is the spec's retry rule as written ("after max_retries re-prompts, hand off to front_desk"). The three-wrong-PINs rule covers wrong PINs, not silence. |
| 13 | Speech during non-listening prompts is dropped | **Rejected** | Barge-in means cutting a prompt to give input. `transfer_notice`, `goodbye`, `transfer_failed` and `voicemail` take no input, so there is nothing to barge into. The spec's example (notice played in full) fits this. |
| 14 | Keys then speech loses digits | **Fixed** | When keys are pending and the speech holds exactly the remaining digits, the two are joined ("1","2" then "three four" = 1234). |
| 15 | A timer exactly at `end` still fires | **Rejected** | The log covers up to and including `end`'s time. A deadline reached by then with no input has expired, so firing it is consistent with the existing rule that an event at exactly the deadline counts as in time. |
| 16 | `summary` misaligns for t >= 100 | **Fixed** | The time column is 6 wide, as in the brief, and widens (header included) only when some action time needs more. Output for calls under 100 s is unchanged. |
| 17 | Minor or unspecified choices | **Rejected (kept)** | All are reasonable readings of the brief and none contradicts it. |

## Checks run
- `python3 -m pytest -q`: 24 passed (12 original, all unchanged, plus 12 new regression tests).
- Probe logs for every finding (the reviewer's inputs).
- A fuzz of 3,000 random messy logs: no crash, and actions always in time order.
