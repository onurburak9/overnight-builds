# Spec T3: batch_scaler

Write a single Python 3 module `batch_scaler.py` (standard library only) that scales a hot sauce
recipe to a number of bottles and checks acidity.

## API

```python
def scale(recipe: dict, bottles: int, bottle_ml: float = 148, waste: float = 0.10,
          pot_ml: float = 8000) -> dict: ...
```

`recipe` looks like:

```python
{"yield_ml": 1000,
 "ph": 3.6,                      # optional
 "ingredients": [
     {"name": "habanero", "qty": 12, "unit": "each", "each_g": 12},   # each_g optional
     {"name": "white vinegar", "qty": 1.5, "unit": "cup", "acid": True},
     {"name": "salt", "qty": 2, "unit": "tsp"},
 ]}
```

## Units (U)

- Weight units convert to grams: `g` = 1, `kg` = 1000, `oz` = 28.35. (U1)
- Volume units convert to millilitres: `ml` = 1, `l` = 1000, `tsp` = 5, `tbsp` = 15,
  `cup` = 240. (U2)
- `each` is a count (whole items like peppers or garlic cloves). (U3)
- Unit names are matched case-insensitively. Any other unit raises `ValueError`. (U4)

## Scaling (S)

- `target_ml = bottles * bottle_ml * (1 + waste)`; `factor = target_ml / yield_ml`. (S1)
- Every ingredient quantity is converted to its base unit (g, ml or each), multiplied by
  `factor`, then rounded for output (see R). Output keeps the input order. (S2)
- Batches: `batches = ceil(target_ml / pot_ml)` (at least 1). `per_batch` lists each
  ingredient's scaled amount divided by `batches`, rounded on its own from the unrounded value
  (not by dividing the rounded totals). (S3)

## Rounding and display (R)

- Rounding is half away from zero (2.5 -> 3, 0.25 -> 0.3 at one decimal), never banker's
  rounding. (R1)
- g and ml amounts: below 10 round to 1 decimal; 10 or more round to a whole number. (R2)
- Display: a g amount of 1000 or more (before rounding) is shown in `kg`, an ml amount of 1000
  or more in `l`, both rounded to 2 decimals. (R3)
- `each` amounts are rounded up to a whole number (ceiling), minimum 1 if the scaled amount is
  above 0. (R4)
- Output quantities are `int` when they are whole after rounding and the unit is `g`, `ml` or
  `each`; otherwise `float`. (R5)

## Acidity (A)

- Amounts for the acid ratio treat 1 g = 1 ml; an `each` ingredient counts `each_g` grams per
  item (default 15). Use the unscaled recipe amounts (the ratio does not change with scale). (A1)
- `acid_ratio` = sum of amounts of ingredients with `"acid": True` divided by the sum of all
  amounts, rounded to 3 decimals (R1 rounding). (A2)
- Warnings (a sorted list of strings, possibly empty):
  - recipe has `ph`: `"ph_unsafe"` if `ph > 4.6`; `"ph_margin"` if `4.2 < ph <= 4.6`. (A3)
  - recipe has no `ph`: `"untested_low_acid"` if `acid_ratio < 0.25`. (A4)
  - `"split_batches"` whenever `batches > 1`. (A5)

## Output

```python
{"factor": <round 4 decimals>, "target_ml": <round 1 decimal>, "batches": int,
 "ingredients": [{"name": str, "qty": number, "unit": "g"|"kg"|"ml"|"l"|"each"}, ...],
 "per_batch":   [same shape],
 "acid_ratio": float, "warnings": [str, ...]}
```

(factor and target_ml use R1 rounding.) (O1)

## Errors (V)

`ValueError` for: `bottles` not an `int` (bool counts as not int) or below 1; `bottle_ml` or
`yield_ml` not above 0; `waste` below 0; `pot_ml` not above 0; an ingredient `qty` below 0; an
unknown unit; an empty ingredient list. (V1)
