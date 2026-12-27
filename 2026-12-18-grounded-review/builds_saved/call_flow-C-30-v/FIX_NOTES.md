# Fix notes: call_flow.py against REVIEW.md

Judged against SPEC.md (a brief, so several points are open). The module docstring now records
every decision. Tests: test_call_flow.py, 14 pass (5 original, 1 corrected, 9 new). A 20,000-log
random fuzz found no crashes, and every outcome and step it produced is a valid one.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | Wrong-PIN re-prompts not counted as retries | **Partly fixed** | The brief ties `max_retries` to silence and no-match, and gives wrong PINs their own limit of three. Counting them toward `max_retries` would send the caller to front_desk before the third PIN is tried, so `retries` still leaves them out. A wrong PIN is a real answer, though, so it now resets the count of consecutive no-matches. The reviewer's `max_retries=1` case now plays retry_verify instead of handing off. |
| 2 | A failed transfer to front_desk is never retried | **Fixed** | Literal reading of "If a transfer fails, try front_desk once before giving up": any first failure gets one front_desk attempt, even when the first queue was front_desk. The second failure says transfer_failed. |
| 3 | "ok" ignored even when it is the answer | **Fixed** | The brief's filler rule is about barge-in only. Fillers are now ignored only while a prompt is playing. After the prompt they are matched like any other reply, which usually gives a no-match and a re-prompt. "ok" was not made a yes: as an answer to "anything else?" it is ambiguous. |
| 4 | Filler or low-confidence speech in detect counts as human | **Fixed** | Noise should not override the AMD. In detect, fillers and speech below `min_conf` are now ignored. A human still reaches the greeting through the AMD result or its timeout. |
| 5 | No beep: the voicemail is left anyway | Rejected (kept) | "wait for the beep (up to `beep_timeout`) and leave a voicemail" reads as a limit on the wait, after which the voicemail is left. This is the usual dialer behaviour. |
| 6 | A beep before the AMD result is ignored | **Fixed** | A beep heard during detect is remembered. A later `machine` result then leaves the voicemail at once. |
| 7 | Hangup outcomes (during voicemail, during detect, while ringing) | Rejected (kept) | The brief does not define these. `abandoned` for a hangup after connect is consistent, and `no_answer` stays reserved for a log with no connect. |
| 8 | A log without `end` stays incomplete | Rejected (kept) | The brief defines `end` as the end of the log. Without it, nothing shows that the scheduled steps ran. |
| 9 | Error precedence: out_of_order vs after_end | **Fixed** | Codes are now checked in the order the brief lists them, so out_of_order comes before after_end. |
| 10 | A rejected stray_transfer moves the clock | **Fixed** | A transfer is now tried on a copy of the call state. If it is stray, the real state and `last_t` stay untouched. The original test's line "beep at 0.2 after a rejected transfer at 0.5" relied on the old behaviour, so I added an accepted line at 0.4 to keep it testing out_of_order. |
| 11 | Any spoken digit in verify is a PIN attempt | **Fixed** (partly) | The brief asks for a 4-digit PIN, so speech counts as an attempt only when it holds exactly `len(pin)` digits. Anything else is a no-match. Compound number words ("twelve thirty-four") are still not parsed. Keyed entries ended by `#` or by a timeout still count as attempts. |
| 12 | Menu speech misses | **Partly fixed** | "press one", "option 1" and the like now match. "open" alone no longer means hours: it now needs "are you open", "you open", "open today" or "open tomorrow". Kept as they were: two intents in one reply give a no-match (ambiguous), negation is not handled, and other keys are a no-match. |
| 13 | `pin` edges (length, int, empty) | Rejected | Submitting at `len(pin)` is right for a non-default PIN. An int with leading zeros can't be recovered. An empty PIN is outside the brief. |
| 14 | A late answer is credited to the fallback queue | Rejected | The log can't tell the two apart. Noted only. |
| 15 | Bad parameters crash | **Fixed** (partly) | A wrong type, NaN, infinite or negative value now falls back to its default. A huge `max_retries` with zero `no_input` and zero `prompt_len` still loops once per retry, which is bounded but slow. |
| 16 | Events after the agent's hangup are silently accepted | Rejected | The brief has no error code for this case. |
| 17 | `summary` with no errors, wide times, null ended_at | Rejected (kept) | The brief's example output is matched exactly. With no errors, the errors section is left out, because the brief doesn't show that case. |
