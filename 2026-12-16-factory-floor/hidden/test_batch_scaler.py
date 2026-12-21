"""Hidden acceptance suite for T3. Test names start with the spec clause id they check."""
import pytest
from batch_scaler import scale


def rec(*ings, yield_ml=1000, **extra):
    r = {"yield_ml": yield_ml, "ingredients": [dict(i) for i in ings]}
    r.update(extra)
    return r


def ing(name, qty, unit, **kw):
    d = {"name": name, "qty": qty, "unit": unit}
    d.update(kw)
    return d


def by_name(lst):
    return {d["name"]: (d["qty"], d["unit"]) for d in lst}


BASIC = rec(ing("pepper mash", 500, "g"), ing("vinegar", 400, "ml", acid=True), ing("salt", 20, "g"))


def test_S1_factor_and_target():
    r = scale(BASIC, 10)
    assert r["target_ml"] == 1628.0
    assert r["factor"] == 1.628
    assert r["batches"] == 1


def test_S1_custom_bottle_and_waste():
    r = scale(BASIC, 4, bottle_ml=250, waste=0)
    assert r["target_ml"] == 1000.0 and r["factor"] == 1.0


def test_S2_order_kept_and_scaled():
    r = scale(BASIC, 10)
    assert [d["name"] for d in r["ingredients"]] == ["pepper mash", "vinegar", "salt"]
    assert by_name(r["ingredients"]) == {"pepper mash": (814, "g"), "vinegar": (651, "ml"), "salt": (33, "g")}


def test_R3_kg_and_l_display():
    r = scale(rec(ing("mash", 700, "g"), ing("vinegar", 0.7, "l", acid=True)), 10)
    # 700 * 1.628 = 1139.6 g -> 1.14 kg ; 700 ml * 1.628 = 1139.6 -> 1.14 l
    assert by_name(r["ingredients"]) == {"mash": (1.14, "kg"), "vinegar": (1.14, "l")}
    assert isinstance(r["ingredients"][0]["qty"], float)


def test_R3_threshold_uses_unrounded():
    r = scale(rec(ing("a", 999.6, "g"), ing("b", 999.4, "ml", acid=True)), 4, bottle_ml=250, waste=0)
    # 999.6 g stays in g (rounds to 1000 g as a whole number), 999.4 ml -> 999
    assert by_name(r["ingredients"]) == {"a": (1000, "g"), "b": (999, "ml")}


def test_R2_small_amounts_one_decimal():
    r = scale(rec(ing("xanthan", 1, "g"), ing("vinegar", 999, "ml", acid=True)), 10)
    assert by_name(r["ingredients"])["xanthan"] == (1.6, "g")


def test_R1_half_up_one_decimal():
    # 0.25 g * 1.0 = 0.25 -> 0.3 (banker's would also give 0.2)
    r = scale(rec(ing("x", 0.25, "g"), ing("v", 500, "ml", acid=True)), 4, bottle_ml=250, waste=0)
    assert by_name(r["ingredients"])["x"] == (0.3, "g")


def test_R1_half_up_whole():
    r = scale(rec(ing("x", 12.5, "g"), ing("y", 14.5, "ml"), ing("v", 500, "ml", acid=True)), 4, bottle_ml=250, waste=0)
    assert by_name(r["ingredients"])["x"] == (13, "g")
    assert by_name(r["ingredients"])["y"] == (15, "ml")


def test_R2_boundary_ten():
    r = scale(rec(ing("x", 9.96, "g"), ing("v", 500, "ml", acid=True)), 4, bottle_ml=250, waste=0)
    assert by_name(r["ingredients"])["x"] == (10, "g")


def test_R5_types():
    r = scale(rec(ing("x", 12.0, "g"), ing("y", 2.5, "g"), ing("v", 500, "ml", acid=True)), 4, bottle_ml=250, waste=0)
    d = by_name(r["ingredients"])
    assert d["x"] == (12, "g") and type(r["ingredients"][0]["qty"]) is int
    assert d["y"] == (2.5, "g") and type(r["ingredients"][1]["qty"]) is float
    r = scale(rec(ing("x", 3.0, "g"), ing("v", 500, "ml", acid=True)), 4, bottle_ml=250, waste=0)
    assert type(r["ingredients"][0]["qty"]) is int and r["ingredients"][0]["qty"] == 3


def test_R4_each_ceiling():
    r = scale(rec(ing("habanero", 12, "each"), ing("garlic", 0.1, "each"), ing("v", 500, "ml", acid=True)), 10)
    # 12 * 1.628 = 19.536 -> 20 ; 0.1 * 1.628 = 0.1628 -> 1
    assert by_name(r["ingredients"]) == {"habanero": (20, "each"), "garlic": (1, "each"), "v": (814, "ml")}
    assert type(r["ingredients"][0]["qty"]) is int


def test_R4_each_exact_whole_not_bumped():
    r = scale(rec(ing("pepper", 5, "each"), ing("v", 500, "ml", acid=True)), 8, bottle_ml=250, waste=0)
    assert by_name(r["ingredients"])["pepper"] == (10, "each")


def test_R4_each_zero():
    r = scale(rec(ing("pepper", 0, "each"), ing("v", 500, "ml", acid=True)), 4, bottle_ml=250, waste=0)
    assert by_name(r["ingredients"])["pepper"] == (0, "each")


@pytest.mark.parametrize("unit,qty,expect", [("kg", 0.5, (500, "g")), ("oz", 4, (113, "g")),
                                             ("tsp", 2, (10, "ml")), ("tbsp", 3, (45, "ml")),
                                             ("cup", 1, (240, "ml")), ("l", 0.25, (250, "ml")),
                                             ("ML", 30, (30, "ml")), ("Tbsp", 1, (15, "ml"))])
def test_U_conversions(unit, qty, expect):
    r = scale(rec(ing("x", qty, unit), ing("v", 100, "ml", acid=True)), 4, bottle_ml=250, waste=0)
    assert by_name(r["ingredients"])["x"] == expect


def test_U4_unknown_unit():
    with pytest.raises(ValueError):
        scale(rec(ing("x", 1, "pinch")), 4)


def test_S3_batches_split():
    big = rec(ing("mash", 500, "g"), ing("vinegar", 500, "ml", acid=True), ph=3.5)
    r = scale(big, 60)  # 60 * 148 * 1.1 = 9768 ml -> 2 batches of 8000
    assert r["batches"] == 2
    assert r["warnings"] == ["split_batches"]
    # total 500 * 9.768 = 4884 g ; per batch 2442 g -> 2.44 kg
    assert by_name(r["ingredients"])["mash"] == (4.88, "kg")
    assert by_name(r["per_batch"])["mash"] == (2.44, "kg")


def test_S3_per_batch_from_unrounded():
    # each: total 0.6*... check per batch ceil of unrounded / batches
    r = scale(rec(ing("pepper", 1, "each"), ing("v", 1000, "ml", acid=True), ph=3.0), 10, bottle_ml=1000, waste=0, pot_ml=4000)
    # factor 10, total 10 peppers, batches ceil(10000/4000) = 3, per batch 3.33 -> 4
    assert r["batches"] == 3
    assert by_name(r["ingredients"])["pepper"] == (10, "each")
    assert by_name(r["per_batch"])["pepper"] == (4, "each")
    assert by_name(r["per_batch"])["v"] == (3.33, "l")


def test_S3_per_batch_rounding_independent():
    # 24.6 g * factor 1.0 = total 25 g; per batch 24.6 / 2 = 12.3 -> 12 (from unrounded),
    # not 25 / 2 = 12.5 -> 13 (from the rounded total)
    r = scale(rec(ing("x", 24.6, "g"), ing("v", 1000, "ml", acid=True), ph=3.0), 4, bottle_ml=250, waste=0, pot_ml=600)
    assert r["batches"] == 2
    assert by_name(r["ingredients"])["x"] == (25, "g")
    assert by_name(r["per_batch"])["x"] == (12, "g")


def test_S3_exact_pot_one_batch():
    r = scale(BASIC, 4, bottle_ml=250, waste=0, pot_ml=1000)
    assert r["batches"] == 1 and "split_batches" not in r["warnings"]


def test_A2_acid_ratio():
    r = scale(BASIC, 10)
    assert r["acid_ratio"] == round(400 / 920, 3) == 0.435


def test_A1_each_g_and_default():
    r = scale(rec(ing("habanero", 10, "each", each_g=20), ing("vinegar", 200, "ml", acid=True)), 4)
    assert r["acid_ratio"] == 0.5
    r = scale(rec(ing("habanero", 10, "each"), ing("vinegar", 150, "ml", acid=True)), 4)
    assert r["acid_ratio"] == 0.5


def test_A1_ratio_ignores_scale():
    assert scale(BASIC, 1)["acid_ratio"] == scale(BASIC, 50)["acid_ratio"]


def test_A4_low_acid_warning():
    r = scale(rec(ing("mash", 900, "g"), ing("vinegar", 100, "ml", acid=True)), 10)
    assert r["acid_ratio"] == 0.1
    assert r["warnings"] == ["untested_low_acid"]


def test_A4_enough_acid_no_warning():
    r = scale(rec(ing("mash", 750, "g"), ing("vinegar", 250, "ml", acid=True)), 10)
    assert r["warnings"] == []


@pytest.mark.parametrize("ph,expect", [(3.4, []), (4.2, []), (4.21, ["ph_margin"]), (4.6, ["ph_margin"]),
                                       (4.61, ["ph_unsafe"])])
def test_A3_ph(ph, expect):
    r = scale(rec(ing("mash", 900, "g"), ing("vinegar", 100, "ml", acid=True), ph=ph), 10)
    assert r["warnings"] == expect  # low ratio ignored when ph given


def test_A5_sorted_warnings():
    r = scale(rec(ing("mash", 900, "g"), ing("vinegar", 100, "ml", acid=True)), 100)
    assert r["warnings"] == ["split_batches", "untested_low_acid"]


def test_A2_no_acid():
    r = scale(rec(ing("mash", 900, "g")), 1)
    assert r["acid_ratio"] == 0.0 and "untested_low_acid" in r["warnings"]


@pytest.mark.parametrize("kwargs", [dict(bottles=0), dict(bottles=-1), dict(bottles=2.0), dict(bottles=True),
                                    dict(bottles=2, bottle_ml=0), dict(bottles=2, waste=-0.1),
                                    dict(bottles=2, pot_ml=0)])
def test_V1_bad_args(kwargs):
    with pytest.raises(ValueError):
        scale(BASIC, **kwargs)


def test_V1_bad_recipe():
    with pytest.raises(ValueError):
        scale(rec(ing("x", -1, "g")), 2)
    with pytest.raises(ValueError):
        scale(rec(), 2)
    with pytest.raises(ValueError):
        scale(rec(ing("x", 1, "g"), yield_ml=0), 2)


def test_O1_keys():
    r = scale(BASIC, 3)
    assert set(r) == {"factor", "target_ml", "batches", "ingredients", "per_batch", "acid_ratio", "warnings"}
    assert set(r["ingredients"][0]) == {"name", "qty", "unit"}
    assert r["target_ml"] == 488.4 and r["factor"] == 0.4884
