# BUILD_NOTES: turn_fsm

- All 76 visible tests pass on the first run. No visible test contradicts SPEC.md.
- Deviation from PLAN D1: the spec does not say what `vad_off` is before any VAD event.
  PLAN D1 used the time of the first call. The visible test
  `test_R6_transcript_before_any_vad_counts` expects no reply to fire before the first
  real VAD-off event (a final at 0.5 must not reply at 1.0). The spec leaves this open,
  so the module follows the test: transcripts before any VAD event are buffered
  (they "count"), but no reply timer runs until VAD first goes off. Side effect: if VAD
  never fires at all, no reply is ever produced (PLAN tests 8-10, 41 and 58 would differ).
- Other PLAN decisions (D2-D15) are implemented as written, including D3: any
  non-ignored transcript that makes a reply due at or before `t` fires it at `t`.
