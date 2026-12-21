# FIX_NOTES: turn_replay.py review findings

| # | Finding | Decision | Why / what changed |
|---|---------|----------|--------------------|
| 1 | Huge int crashes `_is_num` | **fixed** | "Never crash". `_is_num` now catches `OverflowError` -> `bad_t` / `bad_config`. |
| 2 | Backchannel finals leak into next turn | **fixed** | Backchannels are not real speech. The user state is snapshotted at each vad segment start and restored when the segment is classed as a backchannel. That drops its transcripts and also restores a reply wait the backchannel had cancelled. The wait fires at its deadline if that has already passed. |
| 3 | Pending turn dropped when log ends | **fixed** | The spec asks for "each user turn". At the end of the log (`end` or last line), a pending reply wait becomes a turn at its computed deadline. This does not apply while the user is still speaking. Pending interrupt timers still do not fire. |
| 4 | Late finals after the decision are dropped | rejected | The spec is silent. A turn's text is what the agent knew when it decided, which is the point of the debugging tool. This is now documented in the docstring. |
| 5 | Config does not re-time a pending wait | rejected (documented) | Ambiguous. The existing behaviour is kept: new settings apply to waits started afterwards. The existing test relies on it. |
| 6 | `first_audio` missed for audio started during the wait | **fixed** (partly) | Latency is how long the user waited "before hearing the agent". If audio started after `user_end` and is still playing when the turn is decided, that audio is now `first_audio`. Audio that started before `user_end` is still not counted as the reply. |
| 7 | Tools before first turn not counted | **fixed** | "Track tool time per turn." A tool that starts before any turn exists, or while the next turn is open (user speaking or waiting for a decision), is charged to that upcoming turn. Otherwise it goes to the latest turn. A tool of a turn that never appears is dropped. |
| 8 | ValueError on bad arguments | rejected | "Never crash" is about messy logs. Bad arguments are a caller bug, and failing loudly is clearer. |
| 9 | STT with no VAD ignored | rejected | The spec says the reply comes "after the user stops speaking", so the VAD defines turns. Documented. |
| 10 | Error-code precedence | rejected | The spec gives no order. The order was already documented in the docstring and is kept. |
| 11 | Config must be flat with only the four keys | rejected | Flat keys are the direct reading of "may override the four settings". Being strict surfaces typos as `bad_config`. |
| 12 | Backchannel list / curly quotes | partly fixed | Typographic quotes and apostrophes (`‘’“”«»`) are now stripped, so `ok’` is a backchannel. The word list is a judgement call and was kept. |
| 13 | report() edge cases | partly fixed | Newlines and other whitespace in text are now collapsed to single spaces in the row. The example layout is kept: overflowing widths just widen the row, and nearest-rank percentiles plus the empty case stay as documented. |
| 14 | Minor (BOM, empty text, odd vad) | partly fixed | A leading UTF-8 BOM on a line is now stripped. Empty-text turns still count as user turns (the VAD saw speech). Redundant vad transitions are still ignored silently, because no listed error code fits them. |

## Checks run
- `python3 -m pytest -q`: 13 passed. These are the 6 original tests, which were unchanged and still pass, plus 7 new regression tests built from the review's inputs.
- A random fuzz run of 20,000 generated logs through `replay` and `report`: no exceptions, and every latency was >= 0.
