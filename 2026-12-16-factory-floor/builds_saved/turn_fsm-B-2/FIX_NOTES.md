# FIX_NOTES: turn_fsm (B-2)

`pytest -q test_visible.py`: 76 passed after fixes.

1. No reply before first VAD event (R6) — REJECTED (kept as built).
   The spec never defines `vad_off` before the first VAD-off. R6's "count normally" is
   satisfied: such transcripts are buffered and included in the next reply. The visible
   tests `test_R6_transcript_before_any_vad_counts` / `test_R6_partial_before_any_vad_counts`
   pin the behaviour: no reply before the first real VAD-off. Every alternative reading
   (vad_off = 0, first call's t, transcript's t) contradicts them, so the tests are the tie-breaker.
   Known consequence: if VAD never fires, no reply is ever produced.
2. Empty final as "last final" (R2) — REJECTED. R1 says empty finals add nothing to the
   buffer; R2's "last final" is read as the last one in the buffer. Visible test
   `test_R1_empty_final_not_last_final` agrees.
3. Float sums break inclusive timers (A2) — FIXED. Due times are rounded to 12 decimals
   (`0.2 + 0.1` -> `0.3`) and compared with a 1e-9 tolerance; a timer within tolerance
   above `t` fires with `at = t`. `tick(0.3)` now returns `[("interrupt", 0.3)]`.
4. Late partial fires at `t` (R3/R4) — REJECTED (not a bug). A reply cannot be due before
   its text exists; applying R4's rule to partials is the only consistent reading.
5. NaN `t` accepted (E1) — FIXED. NaN raises ValueError before any state change.
6. Failing call consumes due timers — FIXED. `on_transcript` validates `text` (None -> "",
   non-str -> TypeError) before firing timers or touching state.
