# Fix notes

Judged each REVIEW.md finding against SPEC.md. Tests: 6 original (unchanged, all pass) + 8 new
regression tests in test_call_flow.py; 14 pass. Also fuzzed 20,000 random logs through
`run_call` + `summary`: no exceptions.

| # | Finding | Verdict | Why / what changed |
|---|---|---|---|
| 1 | Huge int `t`/`conf` raises OverflowError | **Fixed** | Breaks "never crash". `_number` now catches OverflowError, so these give `bad_t` / `bad_field`. |
| 2 | Machine hangs up during voicemail -> `abandoned` | **Fixed** | The voicemail was left (partly); `abandoned` is wrong for a machine. The voicemail prompt now sets the closing outcome, so a hangup there is `voicemail_left`, `hung_up_by: caller`. Same rule as goodbye / transfer_failed. |
| 3 | No front_desk retry when front_desk was the first target | Rejected | "Try front_desk once before giving up": when front_desk was the target it has been tried once. Kept the documented choice. |
| 4 | Late status after transfer timeout credited to front_desk | Rejected | The log has no queue field, so a status can only refer to the transfer in progress. After the timeout that is front_desk. |
| 5 | `max_retries` budget resets after hours | Rejected | The budget is per step (documented). A caller who gets an answer at hours has made progress, so a fresh budget is reasonable, and each loop needs real input. |
| 6 | AMD machine ignored if anything heard first | **Partly fixed** | Fillers and low-confidence speech in `detect` are not "the person speaks", so they no longer mean human (the spec says they shouldn't count). Clear speech before AMD still means human: the spec says so literally. |
| 7 | PIN parsing gaps | **Fixed** | Spoken and keyed digits share one buffer, so a PIN split over utterances or mixed keys/speech works. "oh" next to a digit is 0. An utterance with a run of exactly `len(pin)` digits is checked alone ("I have 2 kids, it's 1234"). A partial entry followed by silence is a wrong PIN, as with keys. |
| 8 | Menu / anything-else gaps | **Mostly fixed** | "press 2" / "option two" (a digit after a key word) now choose. "close" is an hours word ("close my account" -> cancel). "not sure" is no longer yes (negated yes words don't count). "I don't need anything else", "nothing else", "that's it", "I'm good" mean no. **Kept:** "cancel my bill" (two intents, honestly ambiguous: re-prompt), and "ok" after hours (a filler, and "ok" doesn't answer yes or no). |
| 9 | Silence in verify hands unverified caller to front_desk | Rejected | The spec's re-prompt / handoff rule is general ("after max_retries re-prompts, hand off to front_desk"); only wrong PINs end as `verify_failed`. |
| 10 | No beep: voicemail still left at deadline | Rejected | "Wait for the beep (up to beep_timeout) and leave a voicemail": leaving it at the deadline is the natural reading. |
| 11 | Validation rejects plausible events | **Partly fixed** | `"conf": null` is treated as absent; int digits 0-9 are accepted; A-D are valid keys that match nothing (no-match). **Kept:** a malformed line after `end` is `bad_json` (the line can't be read, so it can't be known to be an event after end). |
| 12 | `end` exactly at a no-input deadline produces a prompt | Rejected | Documented rule: at `end`, timers due at or before it fire. The deadline has passed when the log ends; harmless. |
| 13 | `summary()` crashes on a malformed dict | **Fixed** | Cheap to harden: non-dict actions are skipped, odd error entries print as-is, bad counts read 0, non-dict result gives an empty summary. |
| 14 | Layout: no `errors:` line; `t` >= 100 overflows | **Partly fixed** | The `t` column widens to the longest time (the spec example is unchanged at width 6). **Kept:** no `errors:` header when there are none (the example shows it only with errors; an empty header adds nothing). |

Spec gaps decided here: whether front_desk is retried after itself (no), how a hangup during a
voicemail ends (`voicemail_left`), and whether fillers before AMD count as speaking (no).
