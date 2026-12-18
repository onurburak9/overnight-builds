# Fix notes: turn_replay.py

| # | Finding | Result | Why |
|---|---------|--------|-----|
| 1 | A huge JSON integer crashes `replay` with OverflowError | **fixed** | Contradicts "Logs are messy: never crash". `_is_num` now catches `OverflowError` and returns False, so the line is recorded as `bad_t` (for `t`) or `bad_config` (for a config value), as other non-finite numbers already are. |
| 2 | Real words said over the agent are not counted as an interrupt when the transcript arrives after VAD ends | **fixed** | Contradicts "If the user talks over the agent ... or says something real (not just "yeah" / "ok"), count an interrupt." Once an overlapped segment ends without an interrupt, the code now remembers it until speech resumes. A late transcript that is real speech counts an interrupt at its own time, and the segment is then treated as the code already treats interrupted segments: it becomes a turn with `user_end` at its VAD-off. A late backchannel is discarded with the rest of that utterance, following the module's existing backchannel rule, so it no longer leaks into the next turn's text. The module docstring is updated. |
| 3 | `latency` is not exactly `first_audio - user_end` of the returned values | **fixed** | Contradicts "`latency` (`first_audio - user_end`)". `latency` is now computed in `finish()` from the rounded `first_audio` and `user_end`, then rounded to 6 decimals. The spec example is unchanged (0.912). |

"Open questions (spec silent)" in REVIEW.md: left as they are, with no behaviour changes.

## Checks run
- `pytest`: the 4 original tests plus 4 new regression tests (one per finding, plus one for a late backchannel). 8 passed.
- A fuzz run of 3000 random messy logs (including huge ints, bad configs and out-of-order times) through `replay` and `report`: no exceptions, and `latency == round(first_audio - user_end, 6)` held every time.
