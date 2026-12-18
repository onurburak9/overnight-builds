import pytest
from batch_scaler import scale

R = {"yield_ml": 1000, "ph": 3.6, "ingredients": [
    {"name": "habanero", "qty": 12, "unit": "each", "each_g": 12},
    {"name": "white vinegar", "qty": 1.5, "unit": "cup", "acid": True},
    {"name": "salt", "qty": 2, "unit": "tsp"}]}

def test_example():
    r = scale(R, 24)
    assert r["target_ml"] == 3907.2 and r["factor"] == 3.9072 and r["batches"] == 1
    assert r["ingredients"] == [
        {"name": "habanero", "qty": 47, "unit": "each"},
        {"name": "white vinegar", "qty": 1.41, "unit": "l"},
        {"name": "salt", "qty": 39, "unit": "ml"}]
    assert r["acid_ratio"] == round(360 / (144 + 360 + 10), 3)
    assert r["warnings"] == []

def test_batches_and_per_batch():
    r = scale(R, 100, pot_ml=8000)
    assert r["batches"] == 3 and r["warnings"] == ["split_batches"]
    assert r["per_batch"][2] == {"name": "salt", "qty": 54, "unit": "ml"}

def test_half_up_and_types():
    rec = {"yield_ml": 100, "ingredients": [{"name": "x", "qty": 0.25, "unit": "G"},
                                             {"name": "y", "qty": 2.5, "unit": "ml"}]}
    r = scale(rec, 1, bottle_ml=100, waste=0)
    assert r["ingredients"][0] == {"name": "x", "qty": 0.3, "unit": "g"}
    assert r["ingredients"][1]["qty"] == 2.5
    rec["ingredients"][1]["qty"] = 12.5
    r = scale(rec, 1, bottle_ml=100, waste=0)
    assert r["ingredients"][1]["qty"] == 13 and type(r["ingredients"][1]["qty"]) is int
    assert r["warnings"] == ["untested_low_acid"]

def test_kg_and_each_zero():
    rec = {"yield_ml": 100, "ph": 4.6, "ingredients": [{"name": "x", "qty": 2, "unit": "kg"},
                                                       {"name": "e", "qty": 0, "unit": "each"}]}
    r = scale(rec, 1, bottle_ml=100, waste=0)
    assert r["ingredients"][0] == {"name": "x", "qty": 2.0, "unit": "kg"}
    assert type(r["ingredients"][0]["qty"]) is float
    assert r["ingredients"][1]["qty"] == 0
    assert r["warnings"] == ["ph_margin"]
    rec["ph"] = 4.61
    assert scale(rec, 1)["warnings"] == ["ph_unsafe"]

@pytest.mark.parametrize("kw", [dict(bottles=True), dict(bottles=0), dict(bottles=1.0),
    dict(bottles=1, bottle_ml=0), dict(bottles=1, waste=-0.1), dict(bottles=1, pot_ml=0)])
def test_errors(kw):
    with pytest.raises(ValueError):
        scale(R, **kw)

def test_recipe_errors():
    for rec in [{"yield_ml": 0, "ingredients": R["ingredients"]},
                {"yield_ml": 1, "ingredients": []},
                {"yield_ml": 1, "ingredients": [{"name": "a", "qty": -1, "unit": "g"}]},
                {"yield_ml": 1, "ingredients": [{"name": "a", "qty": 1, "unit": "pinch"}]}]:
        with pytest.raises(ValueError):
            scale(rec, 1)
