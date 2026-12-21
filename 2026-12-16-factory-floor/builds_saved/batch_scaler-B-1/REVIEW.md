# Review: batch_scaler.py against SPEC.md (T3)

Reviewed clause by clause. The spec's own example (100 bottles, defaults) gives factor 16.28,
target 16280.0, 3 batches, 196 each / 5.86 l / 163 ml, per batch 66 / 1.95 l / 54, acid_ratio
0.7, warnings ["split_batches"]. Hand-checked, all correct. No clause is plainly broken. The
items below are deviations or possible deviations, most severe first.

## 1. A2: `"acid"` flag uses truthiness, not `True` (medium)
Spec: ingredients "with `"acid": True`". Code: `bool(ing.get("acid", False))`.
Input: `[{"name":"a","qty":1,"unit":"ml","acid":"no"}, {"name":"b","qty":1,"unit":"ml"}]`
gives `acid_ratio` 0.5. Under the spec it should be 0.0 (and add `untested_low_acid`). The same
goes for `"acid": 1` or `"acid": "false"`. A wrong acid count can hide a low-acid warning,
which matters for safety.

## 2. A2/A4: all-zero quantities divide by zero (medium, spec gap)
Input: `{"yield_ml":1000,"ingredients":[{"name":"a","qty":0,"unit":"ml"}]}`, bottles=1.
The spec's ratio is 0/0, which is undefined. The code quietly returns `acid_ratio` 0.0 and
`untested_low_acid`. V1 does not list this as an error. It is a reasonable choice, but the spec
does not say it.

## 3. S3: batches ceiling uses an epsilon (low)
`ceil(target_ml / pot_ml - 1e-9)`. Input: bottles=1, bottle_ml=100, waste=0,
pot_ml=100-5e-8. The true ratio is 1.0000000005, so the spec gives 2 batches and
`split_batches`. The code gives 1 batch and no warning. The epsilon is meant to absorb float
noise (for example 3*148*1.1/... landing on 2.0000000000000004), but it differs from the
literal spec.

## 4. R4: each ceiling uses an epsilon (low)
`ceil(amount - 1e-9)`. Input: yield_ml=1, bottle_ml=1, waste=0, qty=2+5e-10 each. The scaled
amount is above 2, so the spec says 3. The code gives 2. This is the same trade-off as #3.

## 5. V1: errors beyond the list (low)
The code raises `ValueError` in cases V1 does not list:
- `ph` present but not a number (`"ph": "3.5"`).
- `each_g` negative or not a number (`"each_g": -1`).
- A non-finite `bottle_ml`, `waste` or `pot_ml` (`bottle_ml=float("inf")`). The spec's
  "not above 0" test would accept inf.
- Numeric types that are not int or float: `yield_ml=Fraction(1000)` raises "yield_ml must be
  above 0" although it is above 0. The same happens for a `Fraction` or `Decimal` qty.
- `ingredients` passed as a tuple raises the error for a missing list. The spec shows a list.
- `bottles` as an int subclass, for example an `IntEnum`, is rejected (`type(...) is int`).
  The spec excludes only bool.
All of these are defensible, but they are stricter than the spec.

## 6. A3/A4: `"ph": None` is treated as no ph (low, ambiguous)
Input: `{"yield_ml":1000,"ph":None,...}` uses the A4 path (`untested_low_acid`). The key is
present, so a literal reading of "recipe has `ph`" might mean the A3 path, which would then
fail on the comparison. The code's choice is sensible.

## 7. R1: rounding uses the float's shortest repr, not its exact binary value (low, ambiguous)
`_round_half_up` quantizes `Decimal(repr(x))`. Input: 1 kg with yield_ml=1, bottle_ml=2.675,
waste=0 gives 2675 g, shown as 2.68 kg. The exact float 2.675 (2.67499999...) would round to
2.67. This matches the decimal intent of R1 (0.25 -> 0.3), and a test written with Python's
`round` or `Decimal(float)` would disagree.

## 8. U4: unit matching does no whitespace stripping (informational)
`" ml"` raises "unknown unit". Per U4 that is correct, and is noted only as an edge case. A
non-string unit (None) also raises `ValueError`, which is fine.

## 9. R2/R3 boundary: just under 1000 shows as 1000 g (informational, spec-conformant)
Input: 999.6 g scaled gives `{"qty": 1000, "unit": "g"}`, not 1.0 kg. This is correct, because
R3 checks the value before rounding, but a reader may find it surprising. Likewise 9.96 g gives
the int 10 (the 1-decimal branch, then whole), which is correct per R2 and R5.

## Checked and conforming
U1-U3 conversions, including oz -> g. Case-insensitive units. S1 formulas. Input order kept.
per_batch rounded from the unrounded value (S3). R3 kg/l at 2 decimals, always float (R5).
R4 minimum 1, with 0 for 0. R5 int for whole g/ml/each. A1 uses unscaled amounts, each_g
defaults to 15, and each_g on non-each items is ignored. A3 boundaries (4.2 no warning, 4.6
margin, above 4.6 unsafe). A5. Warnings sorted. O1 rounding of factor and target_ml. V1 checks
for bool bottles, bottles < 1, bottle_ml/yield_ml/pot_ml <= 0, waste < 0, qty < 0, unknown
unit and an empty list.
