"""Reference implementation for spec T3 (batch_scaler). Hidden from builders."""
import math
from decimal import Decimal, ROUND_HALF_UP

WEIGHT = {"g": 1, "kg": 1000, "oz": 28.35}
VOLUME = {"ml": 1, "l": 1000, "tsp": 5, "tbsp": 15, "cup": 240}


def rnd(x, places):
    q = Decimal(1).scaleb(-places)
    return float(Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP))


def base(ing):
    unit = str(ing["unit"]).lower()
    qty = ing["qty"]
    if qty < 0:
        raise ValueError("negative qty")
    if unit in WEIGHT:
        return qty * WEIGHT[unit], "g"
    if unit in VOLUME:
        return qty * VOLUME[unit], "ml"
    if unit == "each":
        return qty, "each"
    raise ValueError(f"unknown unit {unit}")


def show(amount, unit):
    if unit == "each":
        q = math.ceil(amount) if amount > 0 else 0
        return int(q), "each"
    if amount >= 1000:
        return rnd(amount / 1000, 2), "kg" if unit == "g" else "l"
    q = rnd(amount, 1) if amount < 10 else rnd(amount, 0)
    if q == int(q):
        q = int(q)
    return q, unit


def scale(recipe, bottles, bottle_ml=148, waste=0.10, pot_ml=8000):
    if isinstance(bottles, bool) or not isinstance(bottles, int) or bottles < 1:
        raise ValueError("bottles")
    if bottle_ml <= 0 or waste < 0 or pot_ml <= 0:
        raise ValueError("params")
    yield_ml = recipe.get("yield_ml", 0)
    if not yield_ml or yield_ml <= 0:
        raise ValueError("yield_ml")
    ings = recipe.get("ingredients") or []
    if not ings:
        raise ValueError("no ingredients")
    bases = [base(i) for i in ings]
    target = bottles * bottle_ml * (1 + waste)
    factor = target / yield_ml
    batches = max(1, math.ceil(target / pot_ml))
    out, per = [], []
    for ing, (amt, unit) in zip(ings, bases):
        q, u = show(amt * factor, unit)
        out.append({"name": ing["name"], "qty": q, "unit": u})
        q, u = show(amt * factor / batches, unit)
        per.append({"name": ing["name"], "qty": q, "unit": u})
    total = acid = 0.0
    for ing, (amt, unit) in zip(ings, bases):
        a = amt * ing.get("each_g", 15) if unit == "each" else amt
        total += a
        if ing.get("acid"):
            acid += a
    ratio = rnd(acid / total, 3) if total > 0 else 0.0
    warnings = []
    if "ph" in recipe and recipe["ph"] is not None:
        ph = recipe["ph"]
        if ph > 4.6:
            warnings.append("ph_unsafe")
        elif ph > 4.2:
            warnings.append("ph_margin")
    elif ratio < 0.25:
        warnings.append("untested_low_acid")
    if batches > 1:
        warnings.append("split_batches")
    return {"factor": rnd(factor, 4), "target_ml": rnd(target, 1), "batches": batches,
            "ingredients": out, "per_batch": per, "acid_ratio": ratio,
            "warnings": sorted(warnings)}
