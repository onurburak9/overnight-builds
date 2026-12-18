# FIX_NOTES: turn_replay.py vs REVIEW.md

| # | Finding | Verdict | Why / what changed |
|---|---------|---------|--------------------|
| 1 | reply_at before the deciding transcript | FIXED | When an stt recomputes the deadline after user_end, deadline = max(t_stt, user_end + silence). Probe now gives 2.0. |
| 2 | 2nd overlap in same user turn ignored | FIXED | Overlap tracking reworked: one episode per user turn, many overlap stretches. Any stretch >= interrupt_min fires (at = stretch start). At most one interrupt per user turn. |
| 3 | Agent audio starting while user speaks | FIXED | The spec says "talks over the agent". I read that as both talking at once, whoever started first. An audio rising edge while the user speaks now opens an overlap stretch. |
| 4 | Real speech in a partial never interrupts | FIXED (limited) | The check now also runs when the turn closes (reply decided or log ends), on the turn's final text. That includes a partial-only turn. Partials are not checked mid-stream, so word fragments ("ye") don't fire. |
| 5 | Interrupt pinned to stale / None turn | REJECTED | Unsolicited audio after a reply looks the same as a reply sent in chunks. Audio stays with the most recent replied turn. `turn: None` is kept for audio that no turn asked for (a greeting) because no turn's reply was interrupted. Now documented. |
| 6 | first_audio unset if audio already playing at reply | REJECTED | Audio already playing is an earlier utterance, not this reply. Using reply_at would invent a latency. The reply's audio is the next rising edge. If none comes, latency is None. |
| 7 | Tool time to wrong turn / dropped | FIXED (first part) | A tool that starts after an open turn's user_end, before its reply, goes to that turn. Otherwise it goes to the last replied turn, or to the open turn if nothing was replied yet. Tools that start before any turn belong to no turn (rejected: no turn exists). |
| 8 | Partial after a final forces max_wait | FIXED | The spec says max_wait applies only when we "only have a partial". If the turn has any final, its last final decides. |
| 9 | config doesn't change a pending decision | REJECTED | The spec is silent. The decision timer starts at user_end with the settings in force then. Config applies to later decisions. |
| 10 | config validation gaps | REJECTED | An empty config is a harmless no-op. Setting min > slow is the user's choice, not invalid. Unknown keys stay `bad_config` so typos like `min_silnce` surface. |
| 11 | Error-code precedence | REJECTED | A deliberate, documented choice. The spec gives no order. |
| 12 | Redundant events / stt with no open turn dropped silently | REJECTED | The spec defines no code for these. Inventing one or using a wrong code (bad_field) would mislead. |
| 13 | Backchannel list too broad ("it", "got") | FIXED | "got" and "it" were removed as single words. Phrases ("got it", "all right", "uh huh", "i see") are now matched as wholes. |
| 14 | None / str input | FIXED | None gives an empty result. A str/bytes input is split into lines. |
| 15 | Report layout on wide values / newlines | FIXED (newlines) | Whitespace in the text column is collapsed to single spaces. Fixed column widths are kept because they match the spec layout. Overflow on huge values is accepted. |
| 16 | Percentile definition | REJECTED | Nearest-rank is a standard choice. The spec example can't tell methods apart. |
| 17 | Unspecified output details | NO CHANGE | These are informational. The behaviour is reasonable and documented. |

Tests: 9 regression tests were added to tests/test_turn_replay.py, one per fixed finding plus the one-interrupt-per-turn rule. All 14 pass (`python3 -m pytest -q tests`), including the original spec-example report test and the 3000-case random no-crash fuzz test.
