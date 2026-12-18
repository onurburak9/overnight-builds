# FIX_NOTES: REVIEW.md findings

Tests: `python3 -m pytest -q test_turn_replay.py` gives 16 passed (the 4 original tests are unchanged and 12 regression tests were added). A random fuzz run of 20k messy logs, including bad keyword arguments, produced no crash.

| # | Finding | Verdict | Why / what changed |
|---|---------|---------|--------------------|
| 1 | Talk-over measures speech length, not overlap | **fixed** | "Talks over the agent for long enough" means the time when both the user and the agent are audible. The code now adds up overlap per speech segment (`overlap_start`/`overlap_stop`) and compares that total with `interrupt_min`. |
| 2 | Agent starting mid-segment is missed | **fixed** | With the same overlap model, overlap starts whenever both are active, whichever started first. |
| 3 | Real-words interrupt credited to an earlier blip | **fixed** | Talk-over state now resets at each new speech segment. Real words count only for the segment that overlapped the agent. A final that comes just after that segment's `vad false` still counts. |
| 4 | Non-Latin or digit speech treated as backchannel | **fixed** | Words are now Unicode `\w` runs, so "停下" and "42" count as real speech. Only filler words, or text with no words at all, count as backchannel. |
| 5 | Float error on exact ties | **fixed** | The deadline comparison now has a 1e-9 tolerance (`_EPS`). |
| 6 | Event at exactly the deadline | **rejected (decided and tested)** | The spec says nothing about ties. Rule: a deadline reached at t is decided before the events at t are applied. This keeps #5 working (a `vad true` exactly at the deadline does not cancel the reply). `test_r6` covers it. |
| 7 | Reply past end of log only without `end` | **fixed** | Both cases now use the same rule. The log ends at `end`, or at the last accepted event when there is no `end`. A deadline after that point is never decided, so `reply_at` stays None. |
| 8 | No transcript still replies after `max_wait` | **rejected** | The spec doesn't cover a VAD-only turn. Using `max_wait` (the longest, most cautious wait) is a reasonable fallback, and the empty text shows the case in the report. |
| 9 | Finals then a newer partial | **partly fixed** | The timing stays at `max_wait`, because the newest speech is only a partial. The text now adds the trailing partial ("Hi. and") instead of dropping it. |
| 10 | Non-list `lines` crashes or splits into characters | **fixed** | A single str or bytes value is split into lines. A non-iterable value, or an iterator that raises, gives an empty or truncated log, never a crash. |
| 11 | Huge int `t` gives `bad_field`; bad kwargs | **fixed** | `_is_num` catches `OverflowError`, so the result is `bad_t`. Invalid keyword settings fall back to their defaults and are recorded as `(0, "bad_config")`, where line 0 means "argument". This choice is mine, because the spec has no line number for arguments. The catch-all `except` is kept as a last resort. |
| 12 | Config doesn't re-time a running silence | **rejected** | The spec is silent. A setting applies to decisions timed after it arrives. A silence timer that has already started keeps the setting it started with. |
| 13 | Config validation choices | **partly fixed** | A value of 0 is now allowed (>= 0, finite). Rejecting a config line with any bad key as a whole is kept, because the line is bad. An empty config is still accepted. Keyword arguments are now validated (see #11). |
| 14 | Error-code precedence and scope | **rejected** | The current order (json, t, type, after_end, order, fields) is consistent and tested. A negative `t` stays `bad_t`, and out-of-order events stay dropped. None of this contradicts the spec. |
| 15 | Tool time goes to the previous decided turn | **rejected** | Tools run while the agent works on the decided turn's reply, so charging them to that turn matches "per turn". |
| 16 | Interrupt `at` is the start of overlap | **rejected** | The spec gives only `"at": t`. The start of the talk-over is the natural moment, and it matches the original test (`at` 2.5). |
| 17 | Report layout edge cases | **partly fixed** | Whitespace in the text, newlines included, is collapsed so each row stays on one line. Kept as they were: wider numbers widen the column, the trailing newline stays (the existing test expects it), p50/p90 use nearest-rank, and the empty-latency and no-errors forms are unchanged. |
| 18 | Minor data shape | **rejected** | `user_end` and `first_audio` are raw input times. The extra backchannel words fit "not just yeah / ok", and those two are examples, not a complete list. When audio is already playing as a turn is decided, that audio belongs to the earlier turn. |
