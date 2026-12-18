# FIX_NOTES: turn_replay.py, review findings

| # | Finding | Verdict | Why / what changed |
|---|---------|---------|--------------------|
| 1 | Crash on huge ints | **Fixed** | `_is_num` catches `OverflowError` and returns False. Huge `t` gives `bad_t`, a huge config value gives `bad_config`, and a huge kwarg falls back to the default. |
| 2 | Real turn lost when agent stops first | **Fixed** | An utterance that began over agent audio is now dropped only if it is a backchannel: not interrupted *and* no real speech in its text. Real speech said after the agent stopped becomes a normal turn. Pure "yeah"/noise is still dropped. |
| 3 | reply_at earlier than the deciding event | **Fixed** | Each pending utterance has a `basis` time (its last stt or config event). The deadline is `max(user_end + wait, basis)`. A pending overlap interrupt is likewise never placed before a config change that shortened `interrupt_min`. |
| 4 | Log-end handling inconsistent | **Fixed** | One policy with or without `end`. Without `end`, the log closes at the last valid event time. Open tools count up to the close time. Timers not due by then don't fire. A pending non-backchannel utterance (finished or still speaking) is kept as a turn with `reply_at: None` ("no decision within the log"), so it is not silently lost. `report` prints `-` for it. |
| 5 | Agent audio before modelled reply_at lost | **Fixed** | If agent audio starts while a finished utterance is pending, the turn is closed at that time: the agent had evidently decided by then. Audio that starts while an utterance is still open is no longer charged to the previous turn. |
| 6 | Newer partial ignored after a final | **Rejected** | The brief literally says "their last final transcript". Kept as is. |
| 7 | Empty final overrides a finished one | **Fixed** | An empty or whitespace final adds no words and no longer changes `last_final`. |
| 8 | Late final after reply makes a new turn | **Rejected** | The reply had already been decided, so a later final is new input. Defensible, and the reviewer agrees. |
| 9 | Interrupt attribution / backchannel list | **Rejected** (kept) | With no prior turn there is no `n`, so `None` is the honest value. `interrupted` marks the turn that was talked over, which is consistent with the `turn` field. The brief's "yeah"/"ok" are examples, and a wider list of fillers is reasonable. |
| 10 | Error precedence / boundaries | **Rejected** (kept) | The brief is silent. The current order is documented and tested, and the choices are reasonable. Invalid kwargs still fall back to the defaults, in the never-crash spirit. |
| 11 | report() edge cases | **Partly fixed** | Newlines in text are folded to spaces. Non-numeric `reply_at`/`latency`/`tool_time` print `-` instead of raising. Kept as is: nearest-rank percentiles, no trailing newline, omitted `errors:` section and a wider `#` column for 100+ turns. The brief is silent on these, and the sample layout is matched exactly. |
| 12 | Extensions (str/bytes input) | No change | Not violations. |

## Checks run
- `pytest`: the original 5 tests plus 7 new regression tests, one per fixed finding. 12 passed. None of the original tests needed changing.
- Each reproduction from REVIEW.md, re-run by hand.
- A fuzz run of 3000 random messy logs (bad types, NaN/Infinity, huge ints, bytes, None, out-of-order times) through `replay` + `report`: no exceptions, and `reply_at >= user_end` always held.
