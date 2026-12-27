# Fix notes: REVIEW.md findings

Each finding was checked against SPEC.md. The fixes are in `call_flow.py`, and the new tests are at
the end of `test_call_flow.py` (14 tests pass). The worked example still matches exactly. A fuzz run
of 3000 random messy logs raised no error and every outcome was a valid one.

| # | Finding | Verdict | What changed / why |
|---|---|---|---|
| 1 | Stray transfer moves the clock | **fixed** | The stray check now runs on a copy of the call. A rejected line fires no timers, so the PIN at 1.5-1.8 verifies. |
| 2 | Crash on non-iterable `lines` | **fixed** | "Never crash" has no exception. A non-iterable input is an empty log (`no_answer`). Bytes are decoded. An iterator that raises partway is recorded as `bad_json` and the replay stops. |
| 3 | Filler or noise in detect counts as human | **fixed** | During detect, fillers and speech below `min_conf` are ignored. The agent keeps waiting for AMD. Clear speech ("hello?") still counts as human. |
| 4 | The first utterance is not parsed | rejected | The brief says to greet and then ask for the PIN, so the agent has not asked for it yet. Not parsing it is now written in the docstring. |
| 5 | Menu keywords route to the wrong place | **fixed** | "close my account" goes to cancel. "open"/"close" mean hours only when no other intent word is present, so "open a billing dispute" goes to billing. A negator up to 3 words before an intent word skips it ("not billing", "don't"). A spoken key ("one", "press 2") acts like the key, but only when the utterance is just the key plus framing words, so "one more thing" is still a no-match. |
| 6 | Hangup during voicemail counts as `abandoned` | **fixed** | A machine is not a caller abandoning the call. A hangup during the voicemail is `voicemail_left` (partial), with `hung_up_by: caller`. A hangup while waiting for the beep is `no_answer`. |
| 7 | A beep before the AMD result is lost | **fixed** | A beep during detect is remembered. A later `machine` result starts the voicemail at once. The beep alone does not decide the AMD result. |
| 8 | Silence in verify leads to an unverified hand-off | rejected | This is the brief's own retry rule ("after max_retries re-prompts, hand off to front_desk"). The front desk is a person who can verify the caller. |
| 9 | Wrong PINs are not counted as retries | rejected | If wrong PINs counted toward `max_retries`, the default of 2 would hand off before the "three wrong PINs end the call" rule could apply. Keeping the two counters separate is the only reading that meets both rules. |
| 10 | Retry count resets after "hours" | rejected | The count is per step. Choosing hours is a successful turn, so the loop is bounded. This is now written in the docstring. |
| 11 | A failed front_desk transfer is not retried | rejected | "Try front_desk once" is already done when front_desk was the first target. The reviewer agrees this reading is reasonable. |
| 12 | Error-code edge cases | partly fixed | A huge integer `t` now gives `bad_t`, not `bad_field` (overflow-safe finiteness check). A leading UTF-8 BOM is stripped. Kept as they were: the check order (now written down), strict typing of `t` and digits, and events after the agent hangs up being dropped silently, since no error code exists for them. |
| 13 | Timing edges | no change | These are deliberate and documented: an event at a deadline wins, timers due exactly at `end` fire, and a log with no `end` stops at its last event. |
| 14 | `summary` crashes on a bad dict; wide `t` breaks alignment | **fixed** | Malformed fields are tolerated, with a minimal fallback if all else fails. The `t` column widens when any time is 100 s or more. Output for normal calls is unchanged. |
