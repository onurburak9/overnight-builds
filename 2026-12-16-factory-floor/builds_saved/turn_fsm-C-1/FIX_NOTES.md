# Fix notes: turn_fsm.py vs SPEC.md (T2)

| # | Finding | Decision | Why |
|---|---------|----------|-----|
| 1 | Float due times miss inclusive firing (A2) | **Fixed** | Spec arithmetic is exact; `0.1+0.2 > 0.3` made a timer due "at t" fire late with a noisy `at`. Timers now fire when `due <= t + 1e-9`, and a due time within 1e-9 of `t` is reported as `t`. This applies to both replies and interrupts. It also keeps interrupt-first tie ordering (A1) correct. |
| 2 | R2 "last final" when the last final was empty | **Rejected** (no change) | R1 says "empty finals add nothing", so an empty final is not part of the buffer. The last final that counts is the last non-empty one. The code already does this. |
| 3 | `vad_off` before any VAD event assumed 0.0 | **Rejected** (kept, documented) | Spec: "VAD starts as not speaking". Transcripts before the first VAD event count with VAD off. R4 expects a computed due time that is already past. Treating VAD as off since time 0 is the reading that fits these clauses. The behaviour with negative times or large clocks follows from that choice. This is a spec gap for the author. |
| 4 | R4 clamp also applied to partial (R3) replies | **Rejected** (no change) | The timer did not exist before the call, so A2 cannot fire it earlier. Reporting `at == t` keeps `at` from being earlier than the event that created the reply, and it matches R4's intent. Spec gap, noted. |
| 5 | NaN `t` accepted, which breaks the E1 check afterwards | **Fixed** | A NaN `t` now raises `ValueError` and changes nothing. A non-numeric `t` raises `TypeError`. |
| 6 | Bad input partly mutates state (E1 "changes nothing") | **Fixed** | `t` and transcript `text` are now checked before any state change or timer firing. A non-str `text` raises `TypeError` and leaves the time and pending timers untouched. |
| 7 | Same-value `on_agent_audio` ignored | **Rejected** (no change) | Matches B4: only True after False is a new playback. |

## Tests
- The original 8 tests in `test_turn_fsm.py` were correct and needed no changes.
- 4 regression tests were added: float-noise reply, float-noise interrupt, NaN, and bad text changes nothing.
- `python3 -m pytest -q`: 12 passed.
- I also ran the review's probes for findings 2 and 4 and the B1/B2 tie cases by hand. The behaviour is as described above.
