# FIX_NOTES: turn_replay review findings

Tests: `python3 -m pytest -q` gives 17 passed. That is the 5 original tests, all unchanged and
still passing, plus 12 new ones. I also ran a 3000-log valid-event fuzz: no valid line is
reported as `bad_field`, and nothing crashes.

| # | Finding | Verdict | Why / what changed |
|---|---------|---------|--------------------|
| 1 | Bad `replay()` args blamed on log lines | **Fixed** | Args are now checked up front with the same rule as `config` (finite number > 0). A bad arg raises `ValueError`. "Never crash" is about messy logs. A bad setting is a caller bug and must not be shown as `bad_field` on valid lines. |
| 2 | Interrupt before first turn lost | **Fixed** | The spec says to count barge-in over the agent. Before any turn it is now recorded as `{"at": t, "turn": None}` because there is no turn to attach it to. |
| 3 | Latency lost when audio starts before modelled `reply_at` | **Fixed** | A playing edge after `user_end` but before commit is stored on the pending segment. That turn gets it as `first_audio`/`latency`. A resume (vad on) clears it. `reply_at` stays the modelled value. Audio still playing from an earlier reply has no new edge, so latency stays `None`: the agent never started a new reply. |
| 4 | Catch-all reports internal faults as `bad_field` | **Partly fixed** | The real trigger was #1, and that is fixed. The guard stays as a last resort because "never crash" outranks it and the spec's code list is closed. Fuzzing shows valid lines no longer reach it. |
| 5 | `end` vs no `end` handle a pending reply differently | Rejected | This is a deliberate decision and an existing test depends on it. `end` says the session stopped before the reply was due. A log without `end` may just be cut off, so the predicted reply is shown. |
| 6 | VAD blip with no transcript becomes a turn | Rejected | The spec is silent. With no finished transcript the turn waits `max_wait`, the same as a partial. Keeping the "speech but nothing transcribed" turn visible helps debugging. |
| 7 | STT with no VAD gives no turns | Rejected | Turns are defined by VAD ("after the user stops speaking"). Without VAD there is no `user_end`, and none of the spec's error codes fits. |
| 8 | Late final transcript dropped | **Fixed** | A final arriving after the turn is committed, before new speech starts, is added to that turn's `text`. STT lags VAD. `reply_at` does not change. It is never added to a discarded backchannel. |
| 9 | Backchannel over audio is not a turn | Rejected | This matches the spec's intent. "yeah"/"ok" over the agent is not a barge-in, and the agent keeps talking, so it never replies to it. |
| 10 | Real-speech interrupt ignores overlap length and agent state | Rejected | Agents usually duck audio on VAD before the final arrives. Requiring audio still playing would miss the main barge-in case. Using the STT time is right because that is when the speech is known to be real. |
| 11 | Backchannel list is a guess | Rejected | The spec gives examples, not a list. "no" is meaningful, so it counts as an interrupt. Long partials are covered by the `interrupt_min` duration rule. |
| 12 | Error-code precedence | Rejected | The order is deterministic, and naming the malformation is more useful than `after_end`. |
| 13 | Config with one unknown key is fully rejected | Rejected | Rejecting the whole config is safer than applying half of it. `interrupt_min: 0` is rejected the same as the arguments are. |
| 14 | Negative `t` is `bad_t` | Rejected | Times are seconds since the log started. Equal timestamps are allowed. |
| 15 | Tool attribution rules | Rejected | These are reasonable, documented defaults. A tool runs for the agent's reply to the last committed turn. |
| 16 | Ties go to the reply | Rejected | This is deterministic and consistent with "reply after silence". |
| 17 | "Looks finished" test too strict | **Fixed (part)** | Closing quotes and brackets after `.?!` are now ignored (`"Really?"`). "wait…" stays unfinished, which is correct. Using only the last *final* is what the spec says. |
| 18 | `report()` crashes on bad input; newlines and wide values | **Fixed (part)** | `report` now accepts non-dict input, non-dict turns, non-numeric values and malformed error entries. Newlines in text and other fields are turned into spaces. Values too wide for the fixed columns widen that row. Truncating would hide data, and the example layout is unchanged. |
| 19 | Percentile method | Rejected | Nearest rank, documented in code. It matches the example. |
| 20 | Rounding to 6 dp | Rejected | This removes float noise (0.9119999…) and is far below report precision. |
