# FIX_NOTES: turn_fsm (T2)

| # | Finding | Decision | Why |
|---|---------|----------|-----|
| 1 | `vad_off` before any VAD event hard-coded to 0.0 | **Fixed** | Spec leaves it undefined but says pre-VAD transcripts "count normally (VAD is off)". With 0.0, any clock not starting at 0 (e.g. `time.monotonic()`) makes every pre-VAD final reply instantly with no silence wait, which is not "normal". Decision: VAD is taken to have gone off at the time of the first call to the manager (session start). For sessions starting at t=0 the behaviour is unchanged. |
| 2 | Silence choice when the last final was empty | **Rejected** | R1: the buffer holds finals and "empty finals add nothing", so the last final in the buffer is the last non-empty one. Code already does this. |
| 3 | Past-due partial reported at `t`, not at `vad_off + max_wait` | **Rejected** | A1 says `at` is when the action *became due*; a partial's reply cannot be due before the partial exists, so it became due at `t`. This is the same logic R4 states for finals. Kept the clamp; added a test. |
| 4 | Float sums miss exact-boundary ticks / report `0.8999999999999999` | **Fixed** | A2 makes timers inclusive; tests written with decimal times must hit the boundary. Due times are now rounded to 9 decimals (`_q`) before comparison and reporting. |
| 5 | NaN `t` accepted and breaks the monotonic check | **Fixed** | NaN is not a valid time and defeats E1. `NaN` now raises `ValueError` and changes nothing. |
| 6 | Minor points (B2 with VAD off, B3 ignored final keeps partial, reply while agent plays, non-bool args) | **Rejected (no change)** | Reviewer found no divergence; each matches the spec text. |

Tests: the original 12 tests in `test_turn_fsm.py` were correct and still pass. Added 6 tests
covering findings 1, 3, 4, 5 and A1 ordering. `python3 -m pytest -q`: 18 passed.
