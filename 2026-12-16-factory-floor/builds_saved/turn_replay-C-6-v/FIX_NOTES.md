# Fix notes: turn_replay.py vs REVIEW.md

1. Huge ints crash — **fixed.** `_num` catches OverflowError, so these lines now give `bad_t` / `bad_config`. The brief says "never crash".
2. Final transcript after VAD off, during agent audio — **fixed.** A non-backchannel final now counts as an interrupt if the agent audio is still playing and the speech it belongs to overlapped that playback, even when VAD has already gone off. Partials still never interrupt: they are unstable, and the brief asks for something "real".
3. Stale final decides a resumed turn — **fixed.** If the newest transcript is a partial (no final after it), the turn waits `max_wait`, and the turn text is the finals plus that partial. This follows the brief: "only a partial transcript -> wait up to max_wait".
4. STT with no VAD produces nothing — **rejected.** Turns are defined by "after the user stops speaking", so they need VAD. None of the brief's fixed error codes fits this case, so I did not invent a new one. It is documented in the docstring.
5. Closing quotes/brackets — **fixed.** Closing quotes and brackets after the `.?!` are ignored. Trailing `...` still counts as finished, because the brief literally says "ends in `.`". Emoji are left as is.
6. report() problems — **partly fixed.** It no longer crashes on non-numeric times (they print as text), and a missing `n` prints `-`. Column overflow for very large values is **rejected**: the brief fixes the layout, and long values just extend the row. The empty-latency line and the omitted `errors:` header are kept as reasonable choices. Nearest-rank percentiles are kept.
7. Bad arguments raise — **partly fixed.** `lines=None` or a non-iterable is now treated as an empty log. Invalid settings still raise ValueError, because that is a caller bug, not a messy log.
8. BOM — **fixed.** A leading `\ufeff` is stripped from each line.
9. Stray tool start moved the clock — **fixed.** `stray_tool` for a start is now decided before any state change: it applies when no turn is decided by that time, which includes a turn whose deadline falls at or before the start. The line now really has no effect.
10. Error precedence — **rejected.** This is an implementation choice and it is documented. Negative `t` as `bad_t` is kept.
11. Config strictness — **partly fixed.** `slow_silence < min_silence` is now accepted, both in config events and in the `replay()` arguments, because the user explicitly set it. Unknown keys still give `bad_config`, so typos show up. An empty config is fine.
12. Backchannel list — **kept** as a documented guess. Dead code (the `.replace("-", " ")`) removed.
13. Smaller choices — **kept**. They are consistent with the brief's example and documented.

Tests: added 10 regression tests to test_turn_replay.py. All 14 pass. A 20k-case random fuzz of replay+report raised no exceptions.
