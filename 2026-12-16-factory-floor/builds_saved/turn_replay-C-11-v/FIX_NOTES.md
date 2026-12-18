# FIX_NOTES: turn_replay.py

Each finding was checked against SPEC.md. Every fix has a regression test in `test_turn_replay.py` (`test_fN_*`).
Results: 18 tests pass (4 original, unchanged, plus 14 new). A 20,000-case random fuzz of messy logs through `replay` and `report` raised no exceptions.

| # | Finding | Decision | Why / what changed |
|---|---------|----------|--------------------|
| 1 | Huge ints crash | **Fixed** | Breaks "never crash". `_is_num` now catches `OverflowError`. Ints over Python's digit limit are parsed as `inf` through `parse_int`, so they become `bad_t`/`bad_config` and are no longer `bad_json` or an exception. |
| 2 | Real turn discarded after brief overlap | **Fixed** | The spec says real speech counts. Utterances are now tracked as a whole. An overlapped utterance is dropped only if it did not interrupt and contains only backchannel words. That is decided when its deadline comes, not at `vad false`. |
| 3 | Late finals leak into next turn | **Fixed** | Transcripts belong to the open utterance, including late ones that arrive before its deadline. Once the utterance has become a turn or been discarded, transcripts with no open utterance are ignored. |
| 4 | Late real words don't interrupt | **Fixed** | Real words arriving for an utterance after it started overlapping agent audio now interrupt, even if the overlap has ended. The limit is one interrupt per overlap. Real words spoken before the overlap began do not interrupt (review case 2b). |
| 5 | `bad_tool` vs `bad_field` | **Rejected** | The spec is ambiguous. A missing or invalid field is `bad_field` for every event type. `bad_tool` is kept as the tool-sequence error (start of a tool that is already running), matching `stray_tool`. Now documented in the docstring. |
| 6a | Earlier turn superseded before audio keeps None | **Rejected** | The agent never replied to that turn separately, so giving it later audio would invent a latency. |
| 6b | Audio already playing at reply_at ignored | **Fixed** | The spec says latency is how long the user waited to hear the agent. Audio that started at or after `user_end` and is still playing at `reply_at` now sets `first_audio`. |
| 7 | Trailing partial dropped | **Fixed** | A partial newer than the last final is added to the text. The final is then not the user's last word, so the wait is `slow_silence` instead of `min_silence`. |
| 8 | Interrupt timestamped before its config | **Fixed** | `_recheck_now` now also fires an overlap that is already due at the config event's time, the same way reply deadlines work. |
| 9 | Interrupts fire past EOF with no `end` | **Rejected** | This is consistent with reply deadlines firing at EOF, since a log with no `end` is assumed to continue unchanged. The docstring now says this covers both kinds of timer. |
| 10 | "Looks finished" heuristic | **Fixed** | Closing quotes and brackets are ignored. Full-width `。？！` count as finished. A trailing `...`/`…` counts as unfinished. |
| 11 | Backchannel gaps | **Partly fixed** | Added `mm-hmm`, `mhmm`, `mmhmm`, `mm-hm`, `mmhm`, `m-hm`. A word in a partial that is a prefix of a backchannel (`ye`) no longer interrupts. A partial like `w` still does, because it cannot be told apart from the start of real speech. |
| 12 | Error precedence inconsistent | **Fixed** | Every `bad_config` check, including the ordering check, now runs before `after_end`/`out_of_order`, as the docstring states. |
| 13 | UTF-8 BOM | **Fixed** | A leading BOM is stripped. |
| 14 | Open tools with no `end` add 0 | **Fixed** | They are now closed at the last accepted event's time, so `tools` and `tool_time` agree. |
| 15 | Report layout edges | **Partly fixed** | Columns widen when a value is too wide, and the header widens with them. The spec example still matches byte for byte. Newlines and control characters in text are shown as spaces. A missing `n` falls back to the row index. **Rejected:** nearest-rank percentiles (the spec doesn't say which method) and the `-` latency line / omitted `errors:` header (the spec doesn't say; both are documented). |
| 16 | Int times in output | **Fixed** | All output times are floats. |
| 17 | Invalid arguments raise | **Rejected** | "Never crash" is about messy log content. Bad keyword arguments are a programmer error, and an explicit `ValueError` is the right response. |
