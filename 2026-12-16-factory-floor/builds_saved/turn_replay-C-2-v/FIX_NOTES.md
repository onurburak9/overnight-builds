# FIX_NOTES: REVIEW.md findings

| # | Finding | Decision | Why / what changed |
|---|---------|----------|--------------------|
| 1 | Real word over agent missed when STT arrives after VAD-off | **Fixed** | A user speech segment that starts while the agent is playing is tracked as a "barge-in". Any STT with real speech that arrives before the next VAD-on counts an interrupt, even if the user or the agent has already stopped. |
| 2 | Trailing partial overrides earlier final | **Fixed** | The spec says to use "their last final transcript", and `max_wait` applies only "if we only have a partial". The wait now comes from the last final whenever there is one. |
| 3 | first_audio lost when agent already playing at reply time | **Rejected** | No event marks when the new reply's audio starts. Using `reply_at` or the older start time would make up a latency. Null is the honest answer. Audio that starts before `reply_at` can't be the reply to that turn. |
| 4 | Late audio start credited to older turn | **Rejected** | When audio starts at 2.6, turn 1 is the only turn that has been replied to. Turn 2 has no reply decision yet, so this audio can only be turn 1's reply. |
| 5 | Final after reply dropped from turn text | **Fixed** | If no turn is open, STT goes to the latest replied turn. A final replaces a partial in the text. It does not change `reply_at`. |
| 6 | Pending reply handled differently with or without `end` | **Fixed** | One rule now applies: a reply fires only at or before the last time the log covers (`end`, or else the last event). A reply still pending at the end of the log is null in both cases. |
| 7 | Float rounding blocks a reply due exactly at the event time | **Fixed** | Deadline, overlap and first-audio comparisons now use a tolerance (`EPS = 1e-9`). |
| 8 | Config can put reply_at before the config event | **Fixed** | The deadline is clamped to `max(base, now)` for every recompute, config included. |
| 9 | Only one interrupt per replied turn | **Fixed** | Duplicates are now removed per barge-in segment, not per turn. Each separate barge-in counts, and one barge-in never counts twice (overlap plus real words). |
| 10 | Agent starting over a user who is already speaking is not an interrupt | **Rejected** | "Talks over the agent" reads as the user barging in. If the agent starts over the user, that is the agent's own early reply, not a user interrupt. This choice is now documented here. |
| 11 | Error-code choices | **Partly fixed** | A tool event with a wrong field type gives `bad_field`. An empty `name` or an unknown `phase` value now gives `bad_tool`, as does a duplicate start. Kept as they were: `stray_tool` for a start with no turn (it can't be attributed); a whole config is `bad_config` if any key or value is bad; a line that can't be parsed reports its parse error before `after_end`; negative `t` gives `bad_t`; the catch-all gives `bad_field`, because "never crash" is the requirement. |
| 12 | `lines` input shapes | **Fixed** | A str or bytes input is split into lines. A non-iterable input such as `replay(5)` returns an empty result with `(1, "bad_json")` instead of raising. |
| 13 | No turn without VAD | **Rejected** | The spec defines turns by "after the user stops speaking", which is VAD. STT alone does not open a turn. |
| 14 | Backchannel list too broad | **Fixed** | "got it", "i see", "uh huh" and "mm hmm" are now phrases. Their words count as backchannel only together, so "I got it" and "i see it" are real speech. |
| 15 | Report layout edge cases | **Partly fixed** | Newlines in text are collapsed. A missing `n` prints `-`. Non-numeric values print `-` instead of raising, and a malformed error entry no longer crashes. Kept as they were: wide values overflow their columns (the layout matches the spec's example, and overflow beats truncation); `errors:` is always printed; percentiles use nearest rank. |
| 16 | Other unstated choices | **Partly fixed** | `_looks_finished` now ignores closing quotes and brackets. Kept as they were: a deadline equal to an event's time fires before that event; times are rounded to 6 decimal places; an unclosed tool is charged up to the end of the log. |

Tests: the original 4 tests are unchanged and pass. 9 regression tests were added to `test_turn_replay.py`. `pytest`: 13 passed.
