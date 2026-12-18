# FIX_NOTES: turn_fsm-B-1

| # | Finding | Decision | Why / change |
|---|---------|----------|--------------|
| 1 | `vad_off` hard-coded to 0.0 before any VAD event | Fixed | R6 says VAD is off but gives no time; t=0 makes a partial at t=100 reply immediately (no `max_wait` grace) and misbehaves with negative times. `vad_off` now defaults to the time of the first accepted call. `on_transcript(100, "what is", False)` -> reply at 103.0. |
| 2 | Float addition makes inclusive timers miss (1.1+0.3) | Fixed | A2 says timers are inclusive. Due times go through `_due()` (snaps float noise to 9 decimals) and fire when `due <= t + 1e-9`; a due within EPS above `t` reports `at == t`. `tick(1.4)` -> `[("interrupt", 1.4)]`. |
| 3 | Already-due partial fires at `t` in the same call | Rejected (kept) | Spec silent; firing at `t` mirrors R4 and is the only sensible `at` (the partial didn't exist earlier). Visible tests accept either reading. |
| 4 | Empty final doesn't count as "last final" for silence | Rejected (kept) | R1: "empty finals add nothing", so they are not part of the buffer whose last final R2 inspects. |
| 5 | Exception after timers fired loses actions / advances time | Fixed | `_run` snapshots state and restores it on any exception, so a failing call changes nothing (in the spirit of E1). |
| 6 | NaN time disables E1 | Fixed | NaN `t` now raises `ValueError` and changes nothing. |
| 7 | Repeated `on_agent_audio(True)` ignored | Rejected (kept) | B4 defines a new playback as True *after* False. |
| 8 | Duplicate content words counted | Rejected (kept) | Spec says "words", not distinct words; literal reading. |
| 9 | Replies not suppressed during playback | Rejected (kept) | No clause gates replies on playback. |

Visible tests were all correct; two tests added (float boundary, NaN). `pytest -q test_visible.py`: 89 passed.
