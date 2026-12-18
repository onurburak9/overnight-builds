# PLAN: batch_scaler (Spec T3)

Module: `batch_scaler.py`, Python 3 stdlib only. One public function:
`scale(recipe, bottles, bottle_ml=148, waste=0.10, pot_ml=8000) -> dict`.

---

## 1. Clauses

| id | restatement |
|----|-------------|
| U1 | Weight units go to grams: g=1, kg=1000, oz=28.35. |
| U2 | Volume units go to ml: ml=1, l=1000, tsp=5, tbsp=15, cup=240. |
| U3 | `each` is a count of whole items (base unit `each`). |
| U4 | Units match case-insensitively. Any other unit raises `ValueError`. |
| S1 | `target_ml = bottles * bottle_ml * (1 + waste)`; `factor = target_ml / yield_ml`. |
| S2 | Each qty is converted to base (g/ml/each), multiplied by factor, then rounded per R. Output keeps input order. |
| S3 | `batches = ceil(target_ml / pot_ml)`, minimum 1. `per_batch` = each unrounded scaled amount / batches, rounded on its own. |
| R1 | Rounding is half away from zero, never banker's. |
| R2 | g/ml amounts: < 10 round to 1 decimal; >= 10 round to whole. |
| R3 | g >= 1000 (unrounded) shown as `kg`; ml >= 1000 (unrounded) shown as `l`; both rounded to 2 decimals. |
| R4 | `each` amounts round up (ceil); minimum 1 when the scaled amount is > 0. |
| R5 | qty is `int` when whole after rounding and the unit is g, ml or each; otherwise `float`. |
| A1 | Acid ratio uses unscaled amounts, 1 g = 1 ml; `each` counts `each_g` grams per item (default 15). |
| A2 | `acid_ratio` = sum(acid ingredients) / sum(all), rounded to 3 decimals with R1. |
| A3 | With `ph`: `ph_unsafe` if ph > 4.6; `ph_margin` if 4.2 < ph <= 4.6. |
| A4 | Without `ph`: `untested_low_acid` if acid_ratio < 0.25. |
| A5 | `split_batches` whenever batches > 1. Warnings list is sorted (possibly empty). |
| O1 | Output dict: factor (R1, 4 dp), target_ml (R1, 1 dp), batches (int), ingredients, per_batch (same shape: name/qty/unit), acid_ratio (float), warnings (list of str). |
| V1 | `ValueError` for: bottles not int (bool is not int) or < 1; bottle_ml <= 0; yield_ml <= 0; waste < 0; pot_ml <= 0; any qty < 0; unknown unit; empty ingredient list. |

---

## 2. Design

### Data structures (module-level constants)

- `_WEIGHT = {"g": 1, "kg": 1000, "oz": 28.35}` (base `"g"`)
- `_VOLUME = {"ml": 1, "l": 1000, "tsp": 5, "tbsp": 15, "cup": 240}` (base `"ml"`)
- `"each"`: base `"each"`, multiplier 1.
- `_DEFAULT_EACH_G = 15`
- `_EPS = 1e-9`: tolerance for ceil (see D7, D8).
- Internal per-ingredient record (tuple or small dict):
  `(name, base_unit, base_qty, acid_amount_contribution, is_acid)`.

### Helpers

- `_round_half_up(x, ndigits) -> float`: `Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-ndigits), ROUND_HALF_UP)`, back to float. `ROUND_HALF_UP` in `decimal` is half away from zero, so negatives are handled too. Using `repr` means the shortest decimal form of the float is rounded, so 1.005 at 2 dp gives 1.01 (built-in `round` gives 1.0). See D6.
- `_display(amount, base) -> (qty, unit)`:
  1. base `each`: amount <= 0 gives `0`; otherwise `max(1, ceil(amount - _EPS))` as int.
  2. base g/ml with amount >= 1000 (unrounded): `(_round_half_up(amount/1000, 2), "kg"/"l")`, always float.
  3. amount < 10: `v = _round_half_up(amount, 1)`; otherwise `v = _round_half_up(amount, 0)`.
  4. Return `int(v)` if `v` is whole, else `v` (float), with unit g/ml.
- `_is_number(x)`: int or float, not bool, finite.

### Order of operations

1. **Validate arguments (V1)**, in this order, raising `ValueError` at the first failure:
   1. `bottles`: `type(bottles) is int` (rejects bool and float such as 3.0), and `>= 1`.
   2. `bottle_ml`: number, `> 0`.
   3. `waste`: number, `>= 0`.
   4. `pot_ml`: number, `> 0`.
   5. `recipe` is a dict; `yield_ml` present, number, `> 0`.
   6. `ingredients` present, a list, non-empty.
   7. For each ingredient in order: `unit` is a str and `unit.lower()` is known (U4); `qty` is a number and `>= 0`; when the unit is `each`, `each_g`, if present, is a number `>= 0`.
   All validation happens before any computation, so a bad ingredient late in the list still raises.
2. **Normalise** each ingredient: base unit and `base_qty = qty * multiplier` (U1-U3). Acid amount: `base_qty` for g/ml; `qty * each_g` (default 15) for each (A1).
3. **Scale** (S1): `target_ml`, `factor` (unrounded, used for all maths).
4. **Batches** (S3): `batches = max(1, ceil(target_ml / pot_ml - _EPS))`.
5. **ingredients** (S2): for each, `_display(base_qty * factor, base)`; output `{"name", "qty", "unit"}` in input order.
6. **per_batch** (S3): for each, `_display(base_qty * factor / batches, base)`, from the unrounded value.
7. **acid_ratio** (A1, A2): `acid_sum / total`, or `0.0` when total is 0 (D9), then `_round_half_up(.., 3)`.
8. **warnings** (A3-A5): ph check if `ph` is present and not None, otherwise the low-acid check on the unrounded ratio (D10). Add `split_batches` if batches > 1. Return `sorted(list)`.
9. **Return** the O1 dict: `factor=_round_half_up(factor, 4)`, `target_ml=_round_half_up(target_ml, 1)`; both floats.

The input `recipe` is never mutated.

---

## 3. Ambiguities and decisions

| # | clause | ambiguity | decision |
|---|--------|-----------|----------|
| D1 | R3/R2 | Is the kg/l switch tested before or after rounding? 999.6 g rounds to 1000. | R3 says "before rounding": the unrounded amount decides. 999.6 g gives `1000` g (int), not 1.0 kg. |
| D2 | R2 | Is the 10 threshold tested on the unrounded value? 9.96 g rounds to 10.0. | Unrounded value decides (< 10, so 1 dp), giving 10.0, which is whole, so R5 makes it int `10` g. |
| D3 | R5 | Are kg/l ever int? | No. R5 allows int only for g, ml, each, so kg/l are always float (2000 g gives `2.0` kg). |
| D4 | R4/R5 | Type and value of each amounts, and of a zero each amount. | Always int. A scaled amount of exactly 0 (qty 0) gives `0`. Minimum 1 applies only when the amount is > 0. |
| D5 | S3/R* | Do per_batch amounts use the same display rules, and can their unit differ from the total? | Yes, full R rules on the per-batch value. The unit can differ (total 1.25 l, per batch 417 ml). per_batch each amounts are ceil'd on their own, so `per_batch * batches` may exceed the total. |
| D6 | R1 | Floats like 1.005 sit just below the half point in binary. | Round the shortest repr string with Decimal ROUND_HALF_UP: 1.005 at 2 dp gives 1.01, 0.25 at 1 dp gives 0.3, 2.5 gives 3. |
| D7 | S3 | Float noise: 5*148*1.1 = 814.0000000000001, so ceil(target/814) would give 2. | Compute `ceil(target_ml/pot_ml - 1e-9)`, min 1. Exactly full pot gives 1 batch. |
| D8 | R4 | Float noise on each: 1000 * 1.6280000000000003 = 1628.0000000000002. | `ceil(amount - 1e-9)`, then min 1 when amount > 0. |
| D9 | A2 | Sum of all amounts is 0 (all qty 0): division by zero. | Not a listed error. `acid_ratio = 0.0`, and A4 then applies normally. |
| D10 | A4/A2 | Is `< 0.25` tested on the rounded or unrounded ratio? (0.2496 rounds to 0.25.) | Unrounded, the safer choice. 0.2496 gives `acid_ratio` 0.25 and still warns `untested_low_acid`. Exactly 0.25 does not warn. |
| D11 | A3/A4 | What counts as "has ph"? | Key `ph` present and value not None. `ph: None` counts as absent. ph is not validated beyond that. A non-number non-None ph raises ValueError (it cannot be compared). |
| D12 | A3 | Boundaries. | ph 4.6 gives `ph_margin`; 4.61 gives `ph_unsafe`; 4.2 gives no warning; 4.21 gives `ph_margin`. With ph present, A4 never applies, even at acid_ratio 0. |
| D13 | A1 | Is `each_g` used for scaling? Does it matter on non-each units? | Only for the acid ratio of `each` ingredients. Ignored on other units. Never in output. |
| D14 | A2 | What does `"acid": True` mean for other values? | Truthy check: `bool(ing.get("acid", False))`. Missing means not acid. |
| D15 | U4 | Whitespace in units (`" g "`)? | Not stripped: unknown unit, ValueError. Only case is ignored. |
| D16 | O1/S2 | Output unit names and extra keys. | Output unit is the base or display unit (`g/kg/ml/l/each`), never the input unit (`cup` becomes ml or l). Output dicts have exactly `name, qty, unit`; `acid` and `each_g` are dropped. |
| D17 | V1 | Missing keys or non-numeric types (missing yield_ml, qty "2", bool qty, NaN/inf). | All raise ValueError (never KeyError/TypeError). Bool is rejected as a number everywhere. NaN/inf are rejected. |
| D18 | V1 | `bottles` = 3.0? | Not an int, so ValueError. |
| D19 | V1 | waste = 0 and qty = 0. | Both allowed (the bounds are "below 0"). |
| D20 | O1 | Types of factor/target_ml/acid_ratio. | Always float (e.g. `1.0`, `1000.0`, `0.0`). batches is int. |
| D21 | S3 | Huge pot relative to target. | batches is 1 at minimum (target > 0 is guaranteed by validation). |

---

## 4. Test list

Notation: `R(ings, ph=None, y=1000)` = `{"yield_ml": y, "ingredients": ings}` plus `"ph"` when given.
`A` = `{"name":"v","qty":500,"unit":"ml","acid":True}`.
`R0` = the spec example recipe (yield 1000, ph 3.6, habanero 12 each each_g 12, white vinegar 1.5 cup acid, salt 2 tsp).
Ingredient tuples below are `(name, qty, unit)`, meaning `{"name":..., "qty":..., "unit":...}`. "pb" = per_batch. Unless stated, `pb == ingredients`.
"std" means `bottle_ml=100, waste=0` (so target = bottles*100, factor = bottles/10 at yield 1000).
Types matter: `10` is int, `10.0` is float.

### Happy path / spec example
1. **T01** `scale(R0, 10)` -> `{"factor":1.628, "target_ml":1628.0, "batches":1, "ingredients":[("habanero",20,"each"),("white vinegar",586,"ml"),("salt",16,"ml")], "per_batch": same, "acid_ratio":0.7, "warnings":[]}` (S1, S2, U2, R2, R4, A1, A2)
2. **T02** `scale(R0, 50)` -> factor 8.14, target_ml 8140.0, batches 2, ingredients `[("habanero",98,"each"),("white vinegar",2.93,"l"),("salt",81,"ml")]`, pb `[("habanero",49,"each"),("white vinegar",1.47,"l"),("salt",41,"ml")]`, acid_ratio 0.7, warnings `["split_batches"]` (S3, R3, A5)
3. **T03** `scale(R0, 100)` -> factor 16.28, target_ml 16280.0, batches 3, ingredients `[("habanero",196,"each"),("white vinegar",5.86,"l"),("salt",163,"ml")]`, pb `[("habanero",66,"each"),("white vinegar",1.95,"l"),("salt",54,"ml")]`, warnings `["split_batches"]` (S3, R4 per batch: 65.12 ceil to 66)
4. **T04** `scale(R0, 1)` -> factor 0.1628, target_ml 162.8, batches 1, ingredients `[("habanero",2,"each"),("white vinegar",59,"ml"),("salt",1.6,"ml")]`, acid_ratio 0.7, warnings [] (R2 < 10, float 1.6)
5. **T05** `scale(R0, 7)` -> factor 1.1396, target_ml 1139.6, ingredients `[("habanero",14,"each"),("white vinegar",410,"ml"),("salt",11,"ml")]` (O1 4-dp factor)
6. **T06** `scale(R([{"name":"x","qty":100,"unit":"g"}, A]), 3)` (all defaults) -> factor 0.4884, target_ml 488.4, batches 1, ingredients `[("x",49,"g"),("v",244,"ml")]`, acid_ratio 0.833, warnings [] (default waste 0.10, bottle_ml 148)
7. **T07** input order kept: `scale(R([A, {"name":"x","qty":100,"unit":"g"}]), 10, std)` -> ingredients `[("v",500,"ml"),("x",100,"g")]` (S2)

### Rounding and display
8. **T08** `R([{"name":"x","qty":9.94,"unit":"g"}, A])`, 10, std -> x `(9.9, "g")` float; acid_ratio 0.981 (R2)
9. **T09** qty 9.96 g, same call -> x `(10, "g")` int (D2, R5); acid_ratio 0.98
10. **T10** qty 0.25 g, same call -> x `(0.3, "g")` (R1 half-up, not banker's 0.2)
11. **T11** qty 12.5 g, same call -> x `(13, "g")` int (R1, R2 whole); acid_ratio 0.976
12. **T12** qty 999.6 g, same call -> x `(1000, "g")` int, not kg (D1); acid_ratio 0.333
13. **T13** qty 1005 g, same call -> x `(1.01, "kg")` (R3, D6: 1.005 to 1.01); acid_ratio 0.332
14. **T14** `{"qty":2,"unit":"KG"}` + A, std -> x `(2.0, "kg")` float (U1, U4, D3); acid_ratio 0.2, warnings `["untested_low_acid"]`
15. **T15** `{"qty":1,"unit":"oz"}` + A, std -> x `(28, "g")` (28.35 rounds to 28); acid_ratio 0.946 (U1)
16. **T16** `R([{"name":"x","qty":1.5,"unit":"L","acid":True},{"name":"y","qty":1,"unit":"Tbsp"}])`, 10, std -> `[("x",1.5,"l"),("y",15,"ml")]`, acid_ratio 0.99 (U2, U4, R3)
17. **T17** `{"qty":10,"unit":"each"}` + A, R with y=1628, `scale(rec, 10)` (defaults) -> x `(10, "each")` (factor 1.0000000000000002 must not ceil to 11; D8); target_ml 1628.0, factor 1.0
18. **T18** `R([{"name":"p","qty":1000,"unit":"each"}, A])`, `scale(rec, 10)` defaults -> p `(1628, "each")`, not 1629 (D8)
19. **T19** `{"qty":1,"unit":"each"}` + A, `scale(rec, 1, 100, 0)` -> factor 0.1, x `(1, "each")` (R4: 0.1 ceils to 1); v `(50,"ml")`; acid_ratio 0.971
20. **T20** `{"qty":0,"unit":"each"}` + A, 10, std -> x `(0, "each")` int (D4); acid_ratio 1.0
21. **T21** `{"qty":0,"unit":"g"}` + A, 10, std -> x `(0, "g")` int (R5); acid_ratio 1.0
22. **T22** `{"qty":1,"unit":"tsp"}` alone, std, bottles 10 -> `(5, "ml")` int; `{"qty":1,"unit":"cup"}` gives `(240,"ml")` (U2)

### Batches and per_batch
23. **T23** pot exactly full: `scale(R([A]), 5, 148, 0.1, 814)` -> target_ml 814.0, factor 0.814, batches 1, ingredients `[("v",407,"ml")]`, warnings [] (D7)
24. **T24** pot just under: `scale(R([A]), 5, 148, 0.1, 813.9)` -> batches 2, ingredients `[("v",407,"ml")]`, pb `[("v",204,"ml")]` (203.5 half-up), warnings `["split_batches"]` (S3, R1)
25. **T25** `R([{"name":"x","qty":0.245,"unit":"g"}, A])`, `scale(rec, 100, 100, 0)` -> factor 10.0, batches 2, ingredients `[("x",2.5,"g"),("v",5.0,"l")]`, pb `[("x",1.2,"g"),("v",2.5,"l")]`. pb x is 1.2 from unrounded 1.225, not 1.3 from 2.5/2 (S3)
26. **T26** `R([{"name":"x","qty":10,"unit":"g"},{"name":"e","qty":5,"unit":"each"}, A])`, `scale(rec, 25, 100, 0, 1000)` -> factor 2.5, batches 3, ingredients `[("x",25,"g"),("e",13,"each"),("v",1.25,"l")]`, pb `[("x",8.3,"g"),("e",5,"each"),("v",417,"ml")]`, acid_ratio 0.855, warnings `["split_batches"]` (unit changes l to ml per batch; D5)
27. **T27** `R([{"name":"x","qty":2.5,"unit":"g"},{"name":"y","qty":7,"unit":"each"}, A])`, `scale(rec, 30, 100, 0, 1000)` -> factor 3.0, batches 3, ingredients `[("x",7.5,"g"),("y",21,"each"),("v",1.5,"l")]`, pb `[("x",2.5,"g"),("y",7,"each"),("v",500,"ml")]`, acid_ratio 0.823
28. **T28** `R([{"name":"x","qty":800,"unit":"g"}], ph=4.21)`, `scale(rec, 100, 100, 0)` -> batches 2, ingredients `[("x",8.0,"kg")]`, pb `[("x",4.0,"kg")]`, acid_ratio 0.0, warnings `["ph_margin","split_batches"]` (sorted; A3+A5)
29. **T29** `R([{"name":"x","qty":1,"unit":"g"}])`, `scale(rec, 200, 100, 0)` -> factor 20.0, target 20000.0, batches 3, ingredients `[("x",20,"g")]`, pb `[("x",6.7,"g")]`, warnings `["split_batches","untested_low_acid"]` (sorted; A4+A5)
30. **T30** huge pot: `scale(R0, 10, pot_ml=1e9)` -> batches 1 (D21)

### Acidity
31. **T31** `R([{"name":"x","qty":800,"unit":"g"},{"name":"v","qty":200,"unit":"ml","acid":True}])`, 10, std -> acid_ratio 0.2, warnings `["untested_low_acid"]` (A4)
32. **T32** 750 g / 250 ml acid, no ph -> acid_ratio 0.25, warnings [] (A4 boundary, strict <)
33. **T33** 7504 g / 2496 ml acid, no ph -> ingredients `[("x",7.5,"kg"),("v",2.5,"l")]`, acid_ratio 0.25, warnings `["untested_low_acid"]` (D10: unrounded 0.2496)
34. **T34** T31 recipe with `ph=4.6` -> warnings `["ph_margin"]` (A3 inclusive upper; A4 suppressed)
35. **T35** T31 recipe with `ph=4.61` -> warnings `["ph_unsafe"]`
36. **T36** `R([{"name":"x","qty":800,"unit":"g"}], ph=4.2)`, 10, std -> acid_ratio 0.0, warnings [] (A3 exclusive lower; A4 suppressed by ph)
37. **T37** each default 15: `R([{"name":"p","qty":10,"unit":"each"},{"name":"v","qty":50,"unit":"ml","acid":True}])`, 10, std -> acid_ratio 0.25 (50/200), warnings [] (A1 default each_g)
38. **T38** A1 is scale-independent: `scale(R0, 1)["acid_ratio"] == scale(R0, 100)["acid_ratio"] == 0.7`
39. **T39** all zero: `R([{"name":"x","qty":0,"unit":"g"}])`, 10, std -> acid_ratio 0.0, warnings `["untested_low_acid"]` (D9)
40. **T40** `ph: None` treated as absent: T31 recipe with `"ph": None` -> warnings `["untested_low_acid"]` (D11)
41. **T41** `each_g` on a g ingredient is ignored: `{"qty":100,"unit":"g","each_g":99}` + 100 ml acid -> acid_ratio 0.5

### Errors (V1 / U4); each -> `ValueError`
42. **T42** bottles = 0; bottles = -1
43. **T43** bottles = True; bottles = 3.0; bottles = "3"
44. **T44** bottle_ml = 0; bottle_ml = -148
45. **T45** waste = -0.01 (while `waste=0` is OK: T08 to T29 use it)
46. **T46** pot_ml = 0; pot_ml = -1
47. **T47** yield_ml = 0; yield_ml = -5; yield_ml missing
48. **T48** ingredients = []; ingredients missing
49. **T49** ingredient qty = -1 (qty 0 is OK, T20/T21)
50. **T50** unit "cups"; unit "lb"; unit " g " (D15); unit missing; unknown unit as the last of several valid ingredients
51. **T51** qty = "2" (D17); qty = True (D17)

### Output shape / misc
52. **T52** `set(result.keys()) == {"factor","target_ml","batches","ingredients","per_batch","acid_ratio","warnings"}`; each ingredient dict has exactly keys `name, qty, unit` (D16); `type(batches) is int`; `type(factor) is float` (D20)
53. **T53** the input recipe dict is unchanged after `scale` (deep-copy compare)
54. **T54** `warnings` is a list (empty list, not None) for T01
