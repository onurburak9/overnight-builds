# FIX_NOTES: turn_replay.py

Each REVIEW.md finding was checked against SPEC.md. Every fix has a regression test in
test_turn_replay.py. All 6 original tests still pass without changes, including the exact
report layout. There are 19 tests in total. I also fuzzed 5,000 random logs straight through
`_one`, so the catch-all handler was not in play. None of them raised.

| # | Finding | Verdict | What changed / why |
|---|---------|---------|--------------------|
| 1 | Real speech dropped as backchannel after any overlap | **Fixed** | The brief never says to drop turns. A segment is now dropped only if it overlapped agent audio, was not an interrupt, and contains only backchannel words. Real words count as an interrupt whenever the segment has overlapped agent audio, even when the transcript arrives after the audio stops. They also count if the words were already said when the overlap began. `at` is the later of the transcript time and the overlap start. Both review examples now give a turn and an interrupt. |
| 2 | Newest transcript used instead of last final | **Fixed** | The brief says "last final" and "only a partial". The wait now comes from the last final, and `max_wait` applies only when there is no final. The turn text is the finals. The partial is used only when there is no final, so the stale "uh" no longer shows up. |
| 3 | Real-text test is ASCII only | **Fixed** | Words are now matched with Unicode `\w`. |
| 4 | Backchannel list swallows real answers | **Fixed** | The brief's examples are only fillers ("yeah", "ok"). I removed words that carry meaning: yes, right, sure, cool, alright, got, it, i, see, gotcha. Only filler and acknowledgement sounds are left. |
| 5 | Transcripts outside a segment discarded | **Fixed** | A late final, arriving after its turn was decided and before new speech, now updates that turn's text. If the turn only had a partial, the final replaces it; otherwise it is appended. Logs with no VAD events now work: each transcript opens or extends a segment, and its time is taken as `user_end`. The brief does not require VAD. |
| 6 | Config applied retroactively | **Fixed** | A decision is never earlier than the config event that changed the settings. |
| 7 | Whole config rejected for one bad key; 0 rejected | **Partly fixed** | 0 is now accepted, since `interrupt_min: 0` and `min_silence: 0` have a clear meaning. A config with an unknown or bad key is still rejected whole, keeping the rule that a rejected line changes no state. This is documented. |
| 8 | Error codes depend on value kind | **Fixed** (mostly) | Any bad `phase` is now `bad_tool`. A huge integer `t` is now `bad_t` (`OverflowError` is caught). The fuzzing found no path to the catch-all handler, which stays as a last-resort guard. A malformed line after `end` stays `bad_json`, a choice the brief leaves open. This is documented. |
| 9 | Speech resuming exactly at deadline splits turn | **Fixed** | `vad speaking=true` at exactly the due time now continues the turn. Other events at that time still see the decision, so agent audio exactly at `reply_at` still counts as `first_audio`. |
| 10 | Finished-sentence test is literal | **Fixed** | Closing quotes and brackets are ignored. `...` and `…` count as unfinished. Full-width 。？！ count as finished. |
| 11 | Cumulative finals duplicated | **Fixed** | A final that extends the previous final replaces it. A final that only repeats part of the previous one is ignored. |
| 12 | first_audio missed if audio already playing | **Partly fixed** | If agent audio started after `user_end` (during the silence), that audio is the reply, so it becomes `first_audio`. Audio that was already playing before the user stopped is the old reply, so it still does not count. |
| 13 | Tool time: overlap double-counts, early runs dropped, auto-close | **Partly fixed** | `tool_time` is now the wall time the turn's runs cover, so overlapping runs count once. That fits "how long the user waited". A run before the first turn has no turn to belong to, and auto-closing at `end` or the last event is a reasonable choice. Both are kept and documented. |
| 14 | Bad kwargs lose data silently | **Fixed** | `replay()` raises `ValueError` for a non-numeric or negative setting. That is a caller error, not log data, so "never crash" does not apply. The guard around `finish()` stays, but it can no longer be hit through bad settings. |
| 15 | report() edge cases | **Partly fixed** | Newlines and runs of whitespace in the text are collapsed. `report` now tolerates None or non-dict input, non-dict turns, non-numeric values and malformed error entries. Kept: the `#` column widens past 99, nearest-rank percentiles, no `errors:` section when there are none, and `-` for missing values. All are choices the brief leaves open. |
| 16 | Minor / documented choices | **No change** | These are informational, and each one is consistent with the sample and with the docstring. |

The module docstring was updated to describe the new behaviour.
