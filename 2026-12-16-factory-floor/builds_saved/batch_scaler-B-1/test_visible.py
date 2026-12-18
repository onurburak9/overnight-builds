"""Visible tests for batch_scaler (Spec T3). Expected values worked out by hand from SPEC.md."""
import pytest

from batch_scaler import scale


# ---------------------------------------------------------------- helpers

def R0():
    """The spec example recipe."""
    return {"yield_ml": 1000,
            "ph": 3.6,
            "ingredients": [
                {"name": "habanero", "qty": 12, "unit": "each", "each_g": 12},
                {"name": "white vinegar", "qty": 1.5, "unit": "cup", "acid": True},
                {"name": "salt", "qty": 2, "unit": "tsp"},
            ]}


def rec(ings, ph=None, y=1000):
    r = {"yield_ml": y, "ingredients": ings}
    if ph is not None:
        r["ph"] = ph
    return r


def ing(name, qty, unit, **kw):
    d = {"name": name, "qty": qty, "unit": unit}
    d.update(kw)
    return d


def acid():
    return ing("v", 500, "ml", acid=True)


# "std": bottle_ml=100, waste=0 -> target = bottles*100; at yield 1000 and 10 bottles, factor 1.0
STD = {"bottle_ml": 100, "waste": 0}


def check_entries(actual, expected):
    """expected: list of (name, qty, unit); qty type (int vs float) must match too."""
    assert len(actual) == len(expected)
    for a, (name, qty, unit) in zip(actual, expected):
        assert a["name"] == name
        assert a["unit"] == unit, (name, a)
        assert type(a["qty"]) is type(qty), (name, a["qty"], qty)
        assert a["qty"] == pytest.approx(qty, abs=1e-9), (name, a["qty"], qty)


def check_float(value, expected):
    assert type(value) is float
    assert value == pytest.approx(expected, abs=1e-12)


def one(qty, unit, bottles=10, **kw):
    """Scale a single test ingredient alongside 500 ml acid, return the test ingredient's entry."""
    r = scale(rec([ing("x", qty, unit), acid()]), bottles, **{**STD, **kw})
    return r["ingredients"][0]


# ---------------------------------------------------------------- U: units

def test_U1_grams_base():
    e = one(50, "g")
    assert (e["qty"], e["unit"]) == (50, "g") and type(e["qty"]) is int


def test_U1_kg_to_grams():
    e = one(0.5, "kg")
    assert (e["qty"], e["unit"]) == (500, "g") and type(e["qty"]) is int


def test_U1_oz_to_grams():
    # 28.35 g -> >= 10 -> whole -> 28
    e = one(1, "oz")
    assert (e["qty"], e["unit"]) == (28, "g") and type(e["qty"]) is int


def test_U1_oz_acid_ratio_uses_grams():
    r = scale(rec([ing("x", 1, "oz"), acid()]), 10, **STD)
    # 500 / 528.35 = 0.94634 -> 0.946
    check_float(r["acid_ratio"], 0.946)


@pytest.mark.parametrize("unit,expected", [
    ("ml", 1), ("l", 1000), ("tsp", 5), ("tbsp", 15), ("cup", 240)])
def test_U2_volume_units_to_ml(unit, expected):
    r = scale(rec([ing("x", 1, unit, acid=True)]), 10, **STD)
    e = r["ingredients"][0]
    if expected >= 1000:
        assert (e["qty"], e["unit"]) == (1.0, "l") and type(e["qty"]) is float
    else:
        assert (e["qty"], e["unit"]) == (expected, "ml") and type(e["qty"]) is int


def test_U3_each_is_count():
    e = one(7, "each")
    assert (e["qty"], e["unit"]) == (7, "each") and type(e["qty"]) is int


def test_U3_each_scaled_spec_example():
    r = scale(R0(), 10)
    assert r["ingredients"][0] == {"name": "habanero", "qty": 20, "unit": "each"}


@pytest.mark.parametrize("unit,expected", [
    ("G", (50, "g")), ("Kg", (2.0, "kg")), ("OZ", (28, "g")), ("ML", (50, "ml")),
    ("L", (1.5, "l")), ("TSP", (5, "ml")), ("Tbsp", (15, "ml")), ("CUP", (240, "ml")),
    ("EACH", (3, "each"))])
def test_U4_case_insensitive(unit, expected):
    qty = {"G": 50, "Kg": 2, "OZ": 1, "ML": 50, "L": 1.5, "TSP": 1, "Tbsp": 1,
           "CUP": 1, "EACH": 3}[unit]
    e = one(qty, unit)
    assert (e["qty"], e["unit"]) == expected
    assert type(e["qty"]) is type(expected[0])


@pytest.mark.parametrize("unit", ["cups", "lb", "pinch", "gram", " g ", "", "c"])
def test_U4_unknown_unit_raises(unit):
    with pytest.raises(ValueError):
        scale(rec([ing("x", 1, unit), acid()]), 10, **STD)


def test_U4_unknown_unit_last_of_several_raises():
    with pytest.raises(ValueError):
        scale(rec([acid(), ing("a", 1, "g"), ing("b", 2, "tsp"), ing("c", 1, "pint")]), 10)


# ---------------------------------------------------------------- S: scaling

def test_S1_factor_and_target_defaults():
    r = scale(R0(), 10)  # 10*148*1.1 = 1628
    check_float(r["factor"], 1.628)
    check_float(r["target_ml"], 1628.0)


def test_S1_factor_custom_args():
    r = scale(rec([acid()], y=500), 4, bottle_ml=250, waste=0.2)
    # 4*250*1.2 = 1200; factor 2.4
    check_float(r["target_ml"], 1200.0)
    check_float(r["factor"], 2.4)


def test_S1_default_waste_and_bottle():
    r = scale(rec([ing("x", 100, "g"), acid()]), 3)
    # 3*148*1.1 = 488.4; factor 0.4884
    check_float(r["target_ml"], 488.4)
    check_float(r["factor"], 0.4884)
    check_entries(r["ingredients"], [("x", 49, "g"), ("v", 244, "ml")])


def test_S1_waste_zero_allowed():
    r = scale(rec([acid()]), 10, bottle_ml=100, waste=0)
    check_float(r["factor"], 1.0)
    check_float(r["target_ml"], 1000.0)


def test_S2_spec_example_10_bottles():
    r = scale(R0(), 10)
    # habanero 12*1.628=19.536 -> 20; vinegar 360*1.628=586.08 -> 586; salt 10*1.628=16.28 -> 16
    check_entries(r["ingredients"], [("habanero", 20, "each"), ("white vinegar", 586, "ml"),
                                     ("salt", 16, "ml")])


def test_S2_spec_example_1_bottle():
    r = scale(R0(), 1)
    # factor .1628: 1.9536 -> 2; 58.608 -> 59; 1.628 -> 1.6
    check_float(r["factor"], 0.1628)
    check_float(r["target_ml"], 162.8)
    check_entries(r["ingredients"], [("habanero", 2, "each"), ("white vinegar", 59, "ml"),
                                     ("salt", 1.6, "ml")])


def test_S2_spec_example_7_bottles():
    r = scale(R0(), 7)
    # 7*148*1.1 = 1139.6; factor 1.1396; 13.6752 -> 14; 410.256 -> 410; 11.396 -> 11
    check_float(r["factor"], 1.1396)
    check_float(r["target_ml"], 1139.6)
    check_entries(r["ingredients"], [("habanero", 14, "each"), ("white vinegar", 410, "ml"),
                                     ("salt", 11, "ml")])


def test_S2_keeps_input_order():
    r = scale(rec([acid(), ing("x", 100, "g"), ing("b", 2, "each")]), 10, **STD)
    assert [e["name"] for e in r["ingredients"]] == ["v", "x", "b"]
    assert [e["name"] for e in r["per_batch"]] == ["v", "x", "b"]
    check_entries(r["ingredients"], [("v", 500, "ml"), ("x", 100, "g"), ("b", 2, "each")])


def test_S2_output_unit_is_base_not_input():
    r = scale(R0(), 10)
    assert [e["unit"] for e in r["ingredients"]] == ["each", "ml", "ml"]


def test_S3_single_batch_per_batch_equals_total():
    r = scale(R0(), 10)
    assert r["batches"] == 1 and type(r["batches"]) is int
    assert r["per_batch"] == r["ingredients"]


def test_S3_two_batches_spec_example():
    r = scale(R0(), 50)
    # target 8140 -> ceil(8140/8000) = 2
    check_float(r["factor"], 8.14)
    check_float(r["target_ml"], 8140.0)
    assert r["batches"] == 2
    check_entries(r["ingredients"], [("habanero", 98, "each"), ("white vinegar", 2.93, "l"),
                                     ("salt", 81, "ml")])
    # per batch: 48.84 -> 49; 1465.2 -> 1.47 l; 40.7 -> 41
    check_entries(r["per_batch"], [("habanero", 49, "each"), ("white vinegar", 1.47, "l"),
                                   ("salt", 41, "ml")])


def test_S3_three_batches_spec_example():
    r = scale(R0(), 100)
    # target 16280 -> 3 batches
    assert r["batches"] == 3
    check_entries(r["ingredients"], [("habanero", 196, "each"), ("white vinegar", 5.86, "l"),
                                     ("salt", 163, "ml")])
    # per batch: 65.12 -> 66; 1953.6 -> 1.95 l; 54.27 -> 54
    check_entries(r["per_batch"], [("habanero", 66, "each"), ("white vinegar", 1.95, "l"),
                                   ("salt", 54, "ml")])


def test_S3_exactly_full_pot_is_one_batch():
    r = scale(rec([acid()]), 5, bottle_ml=148, waste=0.1, pot_ml=814)
    # 5*148*1.1 = 814 exactly -> 1 batch
    assert r["batches"] == 1
    check_entries(r["ingredients"], [("v", 407, "ml")])


def test_S3_just_over_pot_is_two_batches():
    r = scale(rec([acid()]), 5, bottle_ml=148, waste=0.1, pot_ml=813.9)
    assert r["batches"] == 2
    check_entries(r["ingredients"], [("v", 407, "ml")])
    # 203.5 -> 204 (half away from zero)
    check_entries(r["per_batch"], [("v", 204, "ml")])


def test_S3_per_batch_from_unrounded_value():
    # factor 10, target 10000 -> 2 batches. x: 2.46 total -> 2.5; per batch 1.23 -> 1.2
    # (dividing the rounded total would give 1.25 -> 1.3)
    r = scale(rec([ing("x", 0.246, "g"), acid()]), 100, **STD)
    assert r["batches"] == 2
    check_entries(r["ingredients"], [("x", 2.5, "g"), ("v", 5.0, "l")])
    check_entries(r["per_batch"], [("x", 1.2, "g"), ("v", 2.5, "l")])


def test_S3_per_batch_unit_can_differ_and_each_ceils():
    r = scale(rec([ing("x", 10, "g"), ing("e", 5, "each"), acid()]), 25,
              bottle_ml=100, waste=0, pot_ml=1000)
    # factor 2.5, target 2500 -> 3 batches
    assert r["batches"] == 3
    check_entries(r["ingredients"], [("x", 25, "g"), ("e", 13, "each"), ("v", 1.25, "l")])
    # 8.333 -> 8.3; 4.1667 -> 5; 416.67 -> 417 ml
    check_entries(r["per_batch"], [("x", 8.3, "g"), ("e", 5, "each"), ("v", 417, "ml")])


def test_S3_even_split():
    r = scale(rec([ing("x", 2.5, "g"), ing("y", 7, "each"), acid()]), 30,
              bottle_ml=100, waste=0, pot_ml=1000)
    assert r["batches"] == 3
    check_entries(r["ingredients"], [("x", 7.5, "g"), ("y", 21, "each"), ("v", 1.5, "l")])
    check_entries(r["per_batch"], [("x", 2.5, "g"), ("y", 7, "each"), ("v", 500, "ml")])


def test_S3_kg_per_batch():
    r = scale(rec([ing("x", 800, "g")], ph=4.21), 100, **STD)
    assert r["batches"] == 2
    check_entries(r["ingredients"], [("x", 8.0, "kg")])
    check_entries(r["per_batch"], [("x", 4.0, "kg")])


def test_S3_three_batches_small_amount():
    r = scale(rec([ing("x", 1, "g")]), 200, **STD)
    # target 20000 -> 3 batches; x 20 g, per batch 6.667 -> 6.7
    assert r["batches"] == 3
    check_entries(r["ingredients"], [("x", 20, "g")])
    check_entries(r["per_batch"], [("x", 6.7, "g")])


def test_S3_at_least_one_batch_huge_pot():
    r = scale(R0(), 10, pot_ml=1e9)
    assert r["batches"] == 1


# ---------------------------------------------------------------- R: rounding & display

def test_R1_half_away_one_decimal():
    e = one(0.25, "g")  # 0.25 -> 0.3, not banker's 0.2
    assert (e["qty"], e["unit"]) == (0.3, "g")


def test_R1_half_away_whole():
    e = one(12.5, "g")  # 12.5 -> 13 (banker's would give 12)
    assert (e["qty"], e["unit"]) == (13, "g") and type(e["qty"]) is int


def test_R1_half_away_whole_odd():
    e = one(2.5, "each")  # each ceils anyway -> 3
    assert e["qty"] == 3
    e = one(10.5, "ml")  # 10.5 -> 11 (banker's would give 10)
    assert (e["qty"], e["unit"]) == (11, "ml")


def test_R1_half_away_two_decimals_kg():
    e = one(1005, "g")  # 1.005 kg -> 1.01
    assert (e["qty"], e["unit"]) == (1.01, "kg")


def test_R1_half_away_two_decimals_l():
    e = one(2125, "ml")  # 2.125 l -> 2.13 (banker's would give 2.12)
    assert e["unit"] == "l"
    assert e["qty"] == pytest.approx(2.13, abs=1e-9)


def test_R1_factor_and_target_rounding():
    r = scale(rec([acid()]), 1, bottle_ml=0.25, waste=0)
    # target 0.25 -> 0.3 (1 dp); factor 0.00025 -> 0.0003 (4 dp)
    check_float(r["target_ml"], 0.3)
    check_float(r["factor"], 0.0003)


def test_R1_acid_ratio_half_away():
    # 1 / 16 = 0.0625 -> 0.063 (banker's would give 0.062)
    r = scale(rec([ing("x", 15, "g"), ing("v", 1, "ml", acid=True)]), 10, **STD)
    check_float(r["acid_ratio"], 0.063)


def test_R2_below_ten_one_decimal():
    e = one(9.94, "g")
    assert (e["qty"], e["unit"]) == (9.9, "g") and type(e["qty"]) is float


def test_R2_below_ten_rounds_up_to_whole_int():
    e = one(9.96, "g")  # < 10 -> 1 dp -> 10.0 -> whole -> int 10
    assert (e["qty"], e["unit"]) == (10, "g") and type(e["qty"]) is int


def test_R2_ten_or_more_whole():
    e = one(10.4, "ml")
    assert (e["qty"], e["unit"]) == (10, "ml") and type(e["qty"]) is int
    e = one(123.45, "g")
    assert (e["qty"], e["unit"]) == (123, "g") and type(e["qty"]) is int


def test_R2_ten_exact():
    e = one(10, "g")
    assert (e["qty"], e["unit"]) == (10, "g") and type(e["qty"]) is int


def test_R3_threshold_before_rounding_g():
    e = one(999.6, "g")  # below 1000 before rounding -> g, rounds to 1000
    assert (e["qty"], e["unit"]) == (1000, "g") and type(e["qty"]) is int


def test_R3_threshold_before_rounding_ml():
    e = one(999.5, "ml")
    assert (e["qty"], e["unit"]) == (1000, "ml") and type(e["qty"]) is int


def test_R3_exactly_1000_is_kg_and_l():
    e = one(1000, "g")
    assert (e["qty"], e["unit"]) == (1.0, "kg") and type(e["qty"]) is float
    e = one(1000, "ml")
    assert (e["qty"], e["unit"]) == (1.0, "l") and type(e["qty"]) is float


def test_R3_kg_two_decimals():
    e = one(2, "kg")
    assert (e["qty"], e["unit"]) == (2.0, "kg") and type(e["qty"]) is float
    e = one(1234.5, "g")  # 1.2345 -> 1.23
    assert e["unit"] == "kg" and e["qty"] == pytest.approx(1.23, abs=1e-9)


def test_R3_l_two_decimals():
    r = scale(rec([ing("x", 1.5, "L", acid=True), ing("y", 1, "Tbsp")]), 10, **STD)
    check_entries(r["ingredients"], [("x", 1.5, "l"), ("y", 15, "ml")])


def test_R3_large_amounts_kg_l():
    r = scale(rec([ing("x", 7504, "g"), ing("v", 2496, "ml", acid=True)]), 10, **STD)
    check_entries(r["ingredients"], [("x", 7.5, "kg"), ("v", 2.5, "l")])


def test_R4_each_ceiling():
    r = scale(R0(), 10)  # 19.536 -> 20
    assert r["ingredients"][0]["qty"] == 20


def test_R4_each_minimum_one():
    r = scale(rec([ing("x", 1, "each"), acid()]), 1, bottle_ml=100, waste=0)
    # factor 0.1 -> 0.1 each -> 1
    check_float(r["factor"], 0.1)
    check_entries(r["ingredients"], [("x", 1, "each"), ("v", 50, "ml")])


def test_R4_each_zero_stays_zero():
    e = one(0, "each")
    assert (e["qty"], e["unit"]) == (0, "each") and type(e["qty"]) is int


def test_R4_each_exact_whole_not_bumped():
    # factor 1628/1628 = 1 -> 10 each stays 10
    r = scale(rec([ing("x", 10, "each"), acid()], y=1628), 10)
    check_float(r["factor"], 1.0)
    check_float(r["target_ml"], 1628.0)
    assert r["ingredients"][0]["qty"] == 10
    # 1000 each * 1.628 = 1628 exactly
    r = scale(rec([ing("p", 1000, "each"), acid()]), 10)
    assert r["ingredients"][0]["qty"] == 1628


def test_R5_int_when_whole_g_ml_each():
    r = scale(R0(), 10)
    for e in r["ingredients"]:
        assert type(e["qty"]) is int


def test_R5_float_when_fractional():
    r = scale(R0(), 1)
    assert type(r["ingredients"][2]["qty"]) is float  # 1.6 ml


def test_R5_kg_l_always_float():
    e = one(3000, "g")
    assert (e["qty"], e["unit"]) == (3.0, "kg") and type(e["qty"]) is float
    e = one(3, "l")
    assert (e["qty"], e["unit"]) == (3.0, "l") and type(e["qty"]) is float


def test_R5_zero_g_is_int():
    e = one(0, "g")
    assert (e["qty"], e["unit"]) == (0, "g") and type(e["qty"]) is int


# ---------------------------------------------------------------- A: acidity

def test_A1_spec_example_each_g():
    # habanero 12*12 = 144, vinegar 360, salt 10; 360/514 = 0.7004 -> 0.7
    r = scale(R0(), 10)
    check_float(r["acid_ratio"], 0.7)


def test_A1_each_default_15():
    r = scale(rec([ing("p", 10, "each"), ing("v", 50, "ml", acid=True)]), 10, **STD)
    # 150 + 50 = 200; 50/200 = 0.25 -> no low-acid warning
    check_float(r["acid_ratio"], 0.25)
    assert r["warnings"] == []


def test_A1_ratio_independent_of_scale():
    assert scale(R0(), 1)["acid_ratio"] == scale(R0(), 100)["acid_ratio"]
    check_float(scale(R0(), 100)["acid_ratio"], 0.7)


def test_A1_g_equals_ml():
    r = scale(rec([ing("x", 1, "kg"), ing("v", 1, "l", acid=True)]), 10, **STD)
    check_float(r["acid_ratio"], 0.5)


def test_A1_each_g_ignored_on_non_each():
    r = scale(rec([ing("x", 100, "g", each_g=99), ing("v", 100, "ml", acid=True)]), 10, **STD)
    check_float(r["acid_ratio"], 0.5)


def test_A2_rounding_three_decimals():
    r = scale(rec([ing("x", 100, "g"), acid()]), 3)
    check_float(r["acid_ratio"], 0.833)  # 500/600
    r = scale(rec([ing("x", 9.94, "g"), acid()]), 10, **STD)
    check_float(r["acid_ratio"], 0.981)  # 500/509.94 = 0.98051


def test_A2_all_acid_is_one():
    r = scale(rec([acid()]), 10, **STD)
    check_float(r["acid_ratio"], 1.0)


def test_A2_no_acid_is_zero():
    r = scale(rec([ing("x", 800, "g")], ph=3.5), 10, **STD)
    check_float(r["acid_ratio"], 0.0)


def test_A3_ph_unsafe():
    base = [ing("x", 800, "g"), ing("v", 200, "ml", acid=True)]
    assert scale(rec(base, ph=4.61), 10, **STD)["warnings"] == ["ph_unsafe"]
    assert scale(rec(base, ph=5.0), 10, **STD)["warnings"] == ["ph_unsafe"]


def test_A3_ph_margin_boundaries():
    base = [ing("x", 800, "g"), ing("v", 200, "ml", acid=True)]
    assert scale(rec(base, ph=4.6), 10, **STD)["warnings"] == ["ph_margin"]
    assert scale(rec(base, ph=4.21), 10, **STD)["warnings"] == ["ph_margin"]


def test_A3_ph_safe_no_warning():
    base = [ing("x", 800, "g"), ing("v", 200, "ml", acid=True)]
    assert scale(rec(base, ph=4.2), 10, **STD)["warnings"] == []
    assert scale(R0(), 10)["warnings"] == []


def test_A3_ph_present_suppresses_low_acid():
    r = scale(rec([ing("x", 800, "g")], ph=4.2), 10, **STD)
    check_float(r["acid_ratio"], 0.0)
    assert r["warnings"] == []


def test_A4_untested_low_acid():
    r = scale(rec([ing("x", 800, "g"), ing("v", 200, "ml", acid=True)]), 10, **STD)
    check_float(r["acid_ratio"], 0.2)
    assert r["warnings"] == ["untested_low_acid"]


def test_A4_boundary_exactly_quarter_no_warning():
    r = scale(rec([ing("x", 750, "g"), ing("v", 250, "ml", acid=True)]), 10, **STD)
    check_float(r["acid_ratio"], 0.25)
    assert r["warnings"] == []


def test_A4_compares_rounded_acid_ratio():
    # 2496/10000 = 0.2496 -> acid_ratio 0.25 (A2), which is not < 0.25 -> no warning
    r = scale(rec([ing("x", 7504, "g"), ing("v", 2496, "ml", acid=True)]), 10, **STD)
    check_float(r["acid_ratio"], 0.25)
    assert r["warnings"] == []


def test_A4_kg_recipe_low_acid():
    r = scale(rec([ing("x", 2, "KG"), acid()]), 10, **STD)
    check_float(r["acid_ratio"], 0.2)
    assert r["warnings"] == ["untested_low_acid"]


def test_A5_split_batches():
    assert scale(R0(), 50)["warnings"] == ["split_batches"]


def test_A5_no_split_single_batch():
    assert scale(R0(), 10)["warnings"] == []


def test_A5_sorted_with_ph_margin():
    r = scale(rec([ing("x", 800, "g")], ph=4.21), 100, **STD)
    assert r["warnings"] == ["ph_margin", "split_batches"]


def test_A5_sorted_with_low_acid():
    r = scale(rec([ing("x", 1, "g")]), 200, **STD)
    assert r["warnings"] == ["split_batches", "untested_low_acid"]


def test_A5_sorted_with_ph_unsafe():
    r = scale(rec([ing("x", 800, "g")], ph=5.5), 100, **STD)
    assert r["warnings"] == ["ph_unsafe", "split_batches"]


# ---------------------------------------------------------------- O: output

def test_O1_keys_and_types():
    r = scale(R0(), 50)
    assert set(r) == {"factor", "target_ml", "batches", "ingredients", "per_batch",
                      "acid_ratio", "warnings"}
    assert type(r["batches"]) is int
    assert isinstance(r["factor"], float)
    assert isinstance(r["target_ml"], float)
    assert isinstance(r["acid_ratio"], float)
    assert isinstance(r["warnings"], list)
    for e in r["ingredients"] + r["per_batch"]:
        assert set(e) == {"name", "qty", "unit"}
        assert e["unit"] in {"g", "kg", "ml", "l", "each"}


def test_O1_full_spec_example():
    r = scale(R0(), 10)
    assert r["batches"] == 1
    check_float(r["factor"], 1.628)
    check_float(r["target_ml"], 1628.0)
    check_float(r["acid_ratio"], 0.7)
    assert r["warnings"] == []
    expected = [("habanero", 20, "each"), ("white vinegar", 586, "ml"), ("salt", 16, "ml")]
    check_entries(r["ingredients"], expected)
    check_entries(r["per_batch"], expected)


def test_O1_factor_four_decimals():
    r = scale(rec([acid()], y=3000), 10)  # 1628/3000 = 0.542666.. -> 0.5427
    check_float(r["factor"], 0.5427)


def test_O1_target_one_decimal():
    r = scale(rec([acid()]), 3, bottle_ml=33.33, waste=0)  # 99.99 -> 100.0
    check_float(r["target_ml"], 100.0)


def test_O1_warnings_empty_list():
    assert scale(R0(), 10)["warnings"] == []


# ---------------------------------------------------------------- V: errors

@pytest.mark.parametrize("bottles", [0, -1, True, False, 3.0, "3", None])
def test_V1_bad_bottles(bottles):
    with pytest.raises(ValueError):
        scale(R0(), bottles)


@pytest.mark.parametrize("bottle_ml", [0, -148])
def test_V1_bad_bottle_ml(bottle_ml):
    with pytest.raises(ValueError):
        scale(R0(), 10, bottle_ml=bottle_ml)


@pytest.mark.parametrize("y", [0, -5])
def test_V1_bad_yield_ml(y):
    with pytest.raises(ValueError):
        scale(rec([acid()], y=y), 10)


def test_V1_negative_waste():
    with pytest.raises(ValueError):
        scale(R0(), 10, waste=-0.01)


def test_V1_zero_waste_ok():
    scale(R0(), 10, waste=0)


@pytest.mark.parametrize("pot_ml", [0, -1])
def test_V1_bad_pot_ml(pot_ml):
    with pytest.raises(ValueError):
        scale(R0(), 10, pot_ml=pot_ml)


def test_V1_negative_qty():
    with pytest.raises(ValueError):
        scale(rec([acid(), ing("x", -1, "g")]), 10)


def test_V1_zero_qty_ok():
    r = scale(rec([ing("x", 0, "g"), acid()]), 10, **STD)
    check_float(r["acid_ratio"], 1.0)


def test_V1_unknown_unit():
    with pytest.raises(ValueError):
        scale(rec([ing("x", 1, "quart")]), 10)


def test_V1_empty_ingredients():
    with pytest.raises(ValueError):
        scale(rec([]), 10)


def test_V1_one_bottle_ok():
    assert scale(R0(), 1)["batches"] == 1
