# FIX_NOTES: REVIEW.md findings -> fixed / rejected

| # | Finding | Verdict | What / why |
|---|---------|---------|------------|
| 1 | Huge int in `t` / config crashes (OverflowError) | **Fixed** | `_num` now converts to float under `try/except OverflowError`. Such values give `bad_t` / `bad_config`. The brief says "never crash". |
| 2 | Rejected `stray_tool` start still advanced timers | **Fixed** | The stray check is now made without changing state: stray if no turn has replied and no reply deadline is due at or before the start time. A rejected line changes no state. |
| 3 | Real speech in a barge-in missed when the final comes after VAD stops | **Fixed** | Any non-filler transcript (partial or final) during an overlap now counts an interrupt at its own time. If the overlap ends holding only filler partials, the next final decides: filler is dropped, and anything else counts an interrupt at its own time. The brief says "says something real". |
| 4 | No overlap when the user is already speaking as agent audio starts | **Fixed** | `agent_audio playing=true` while the user is speaking now opens an overlap. The brief says "talks over the agent", whichever started first. |
| 5 | Interrupt with `"turn": None` | **Rejected (documented)** | Talking over a greeting is a real interrupt, and dropping it would lose data. No turn exists to name, so `None` is the honest value. This is now stated in the docstring. |
| 6 | Final followed by a newer partial waits `max_wait` | **Rejected (documented)** | A newer partial means the user kept talking past that final, so its punctuation no longer shows they are done. The review also calls this defensible. Kept as is. |
| 7 | Bad tool fields give `bad_field`, never `bad_tool` | **Fixed** | The brief lists `bad_tool` as its own code. A tool line with a missing or empty `name`, or a `phase` other than start/end, now gives `bad_tool`. A duplicate start still gives `bad_tool`. `bad_field` is kept for vad, stt and agent_audio fields. |
| 8 | Mid-turn config does not reschedule the pending reply | **Fixed** | An accepted config line now recomputes the pending deadline from `user_end` with the new settings. A config that is in force when the decision is made should apply to it. |
| 9 | Trailing quote or bracket hides the punctuation | **Fixed** | `looks_finished` ignores closing quotes and brackets. A trailing `...` or `…` is treated as unfinished (trailing off), so it waits `slow_silence`. |
| 10 | Filler list too broad ("I got it" counted as filler) | **Fixed** | Words like `i`, `it`, `got`, `see`, `sure`, `great`, `cool`, `nice` and `k` were removed from the single-word list. Filler is now an utterance made entirely of filler words or phrases ("uh huh", "got it", "i see"), so "yeah yeah" is still filler but "I got it" is real. |
| 11 | Report columns break on wide or multi-line values | **Fixed** | Columns keep the brief's widths and only widen, header included, when a value is wider. Whitespace and newlines in `text` collapse to single spaces. The brief's example output is unchanged. |
| 12 | Percentiles use nearest-rank | **Rejected** | The brief names no method. Nearest-rank is standard and always returns an observed latency. Left as is. |
| 13 | Smaller open points | **Rejected (kept as documented)** | All of these are reasonable choices on points the brief leaves open, and none breaks it: a deadline equal to the time speech resumes still fires (the silence did last); field errors are reported before after_end and out_of_order; line numbers count blank and `#` lines; a deadline after `end` keeps `reply_at None`; `errors:` is always printed; `max_wait < min_silence` is allowed. |

## Tests
`test_turn_replay.py`: the original 7 tests were kept, with no changes needed, and 11 tests were added, one or more per fixed finding. Result: 18 passed. A random fuzz run of 20,000 messy logs through `replay` and `report` found no crash.
