# Build notes: batch_scaler

- No visible test contradicts SPEC.md. 119/119 pass on the first run.
- Deviation from PLAN.md D10: A4 compares the *rounded* `acid_ratio` with 0.25, not the
  unrounded ratio. SPEC A4 says "`acid_ratio < 0.25`" and A2 defines `acid_ratio` as the
  value rounded to 3 decimals, so the literal spec reads as rounded.
  `test_A4_compares_rounded_acid_ratio` (0.2496 -> 0.25, no warning) agrees with the spec.
