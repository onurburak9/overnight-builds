# Fix notes: batch_scaler

`pytest -q test_visible.py`: 119 passed, before and after the fixes. No visible test was wrong.

1. A2 acid truthiness. **Fixed.** The spec says `"acid": True`. The code now uses
   `ing.get("acid") is True`, so `"no"`, `1` and `"false"` no longer count as acid.
2. All-zero quantities, 0/0. **Rejected (kept).** This is a spec gap and V1 does not list it as
   an error. `acid_ratio` 0.0 (which gives `untested_low_acid`) is the safe choice.
3. Batches epsilon. **Fixed (tightened).** The tolerance is still needed: the visible test
   `test_S3_exactly_full_pot_is_one_batch` computes 814*... / 814 = 1.0000000000000002. The
   fix replaces the absolute 1e-9 with a relative 1e-12 (`_ceil`). This absorbs float noise
   only, so the reviewer's 1.0000000005 case now gives 2 batches.
4. Each epsilon. **Fixed**, with the same `_ceil`. 2+5e-10 each now gives 3. Exact wholes
   such as 1000*1.628 = 1628.0000000000002 still give 1628.
5. Errors beyond V1. **Partly fixed.**
   - bool aside, `bottles` now accepts any int, including an int subclass such as IntEnum.
     The spec excludes only bool.
   - Numbers now accept any `numbers.Real`, such as Fraction, and are converted to float. So
     do `yield_ml`, `qty`, `bottle_ml`, `waste`, `pot_ml`, `each_g` and `ph`.
   - A tuple of ingredients is accepted.
   - Kept as stricter: inf and NaN are rejected, because they would only give inf or NaN
     output. A non-numeric `ph` and a negative `each_g` are rejected, because they are garbage
     inputs that would otherwise crash or give a nonsense ratio. Decimal is not a
     `numbers.Real`, so it is still rejected.
6. `"ph": None` is treated as no ph. **Rejected (kept).** The alternative crashes on the
   comparison. Treating it as absent is the sensible reading of "recipe has `ph`".
7. Rounding on the shortest repr. **Rejected (kept).** It matches R1's decimal intent
   (0.25 -> 0.3, 1.005 kg -> 1.01, 2.125 l -> 2.13). The visible tests depend on it.
8. Whitespace in unit names. **Rejected.** This is already conformant with U4.
9. 999.6 g -> 1000 g. **Rejected.** This is already conformant with R3, which checks the
   value before rounding.
