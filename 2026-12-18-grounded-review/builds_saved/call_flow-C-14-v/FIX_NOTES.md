# Fix notes: call_flow.py against REVIEW.md

The tests run with `python3 -m pytest -q`: 15 pass. That is the 7 original tests unchanged, plus 8 new tests for the findings below. A fuzz run (20,000 random messy logs, with random `max_retries` and `leave_voicemail`) found no crashes in `run_call` or `summary`. The brief's example summary still matches exactly.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | Any number word, or "oh", counts as a PIN attempt | **Fixed** | Speech in the verify step is an attempt only if it gives at least `len(pin)` digits, or if most of its words are digits. Other speech is a no-match, which gets a re-prompt, as the brief says. "oh", "for", "to", "too", "won" and "ate" count as digits only next to a real digit. They are trimmed from the edges of a digit run while the run is longer than the PIN. So "oh it's 1234" now gives 1234, and "one two three for" gives 1234. "oh" was added to the filler words, so "Oh." on its own neither interrupts nor counts. |
| 2 | Menu keywords send common phrasings to the wrong place | **Fixed** | A topic (billing, cancel or hours) now beats a plain request for a person, and the first topic said wins. A word with a negation in the four words before it is skipped. "close/shut ... account/subscription/plan" means cancel. "open"/"close" mean hours only when no object follows them ("open a ticket" is not hours). All four examples in the review now go to the right queue. |
| 3 | Silence after the hours answer ends the call | **Fixed** | The brief's rule is "silence or no match, re-prompt; after max_retries, front_desk", and it lists no exception. Silence and no-match after `hours` now take the same path: `retry_menu`, counted from zero after `hours`, then a handoff. "thanks" / "thank you" now close the call (`completed`), the same as "no". |
| 4 | Wrong PINs don't count toward `max_retries` | **Fixed** (ambiguous) | The literal reading is "after max_retries re-prompts", so every re-prompt in a step now counts, wrong PINs included. A third wrong PIN still ends the call as `verify_failed`. With the defaults, three wrong PINs in a row behave as before (the existing test passes). Mixed silence and wrong PINs now hand off after 2 re-prompts. |
| 5 | A failed front_desk transfer is never retried | **Rejected** | I read "try front_desk once before giving up" as a single fallback attempt at front_desk. When the transfer that failed was already to front_desk, that one attempt has been made. Docstring clarified. |
| 6 | Filler or low-confidence speech during AMD marks the call as human | **Fixed** | Filler and low-confidence speech are now ignored before the AMD check too, as the docstring already said. Key presses still mean human. |
| 7 | Talking over non-question prompts is ignored | **Rejected** | During transfer_notice, goodbye and transfer_failed the agent has nothing to act on. Recording an interrupt that changes nothing would only add noise. Key presses counting as barge-in is standard for an IVR and is kept. This is documented in the module docstring. |
| 8 | Keyed and spoken PIN digits are not combined | **Fixed** | Keyed digits followed by spoken digits are joined when together they fit the PIN length. |
| 9a | A beep before the AMD result is ignored | **Fixed** | A beep heard while waiting for AMD is remembered. A later `machine` result starts the voicemail at once. |
| 9b | A hang-up during the voicemail counts as `abandoned` | **Rejected** | The voicemail was not left in full. The brief has no "partial" outcome, and `abandoned` is its outcome for a hang-up before the end. |
| 9c | `leave_voicemail=False` has no `vm` step | **Rejected** | No voicemail step ran. The outcome `voicemail_skipped` already tells this call apart from one that ended in detection. |
| 10a | A huge integer `t` or `conf` is reported as `bad_json` | **Fixed** | Now `bad_t` / `bad_field`, because `_number` catches the float overflow. |
| 10b | A malformed line after `end` gets its parse code, not `after_end` | **Rejected** | A line that can't be parsed is not an event. The brief does not rank the two codes. |
| 10c | `type` is case-sensitive | **Rejected** | `type` is an exact identifier, so `"Connect"` stays `bad_type`. Accepting `result` and `status` in any case does no harm. The brief doesn't say either way. |
| 10d | Events after the call has finished are dropped silently | **Rejected** | The brief has no error code for them. A transfer event still gets `stray_transfer`, as before. |
| 11 | Bad parameters crash | **Fixed** (cheap) | A parameter that can't be converted, or isn't finite, falls back to its default. `pin=None` gives the default PIN. |
| 12 | Summary columns shift for t >= 100 | **Fixed** | The time column is 6 wide, as in the brief, and widens (header included) only when a time needs more room. |

No test written by the earlier engineer was wrong. Only one new test needed a fix: my own expected time in the wide-summary test was wrong.
