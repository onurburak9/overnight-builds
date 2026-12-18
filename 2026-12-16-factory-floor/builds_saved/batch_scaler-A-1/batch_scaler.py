"""Scale a hot sauce recipe to a number of bottles and check acidity (Spec T3)."""

import math
from decimal import Decimal, ROUND_HALF_UP, ROUND_HALF_EVEN, localcontext

__all__ = ["scale"]

_WEIGHT = {"g": Decimal(1), "kg": Decimal(1000), "oz": Decimal("28.35")}
_VOLUME = {"ml": Decimal(1), "l": Decimal(1000), "tsp": Decimal(5),
           "tbsp": Decimal(15), "cup": Decimal(240)}
_DEFAULT_EACH_G = Decimal(15)
_PREC = 60
# Arithmetic is exact-ish Decimal; this snaps away tiny division residue
# (e.g. 2.4999999...) before the final half-away-from-zero rounding.
_SNAP = Decimal("1e-12")


def _num(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(f"{what} must be a number")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{what} must be finite")
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _snap(d):
    return d.quantize(_SNAP, rounding=ROUND_HALF_EVEN)


def _round(d, places):
    """Half-away-from-zero rounding (R1). Returns a Decimal."""
    return _snap(d).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _ceil(d):
    return int(math.ceil(_snap(d)))


def _unit_info(unit):
    if not isinstance(unit, str):
        raise ValueError(f"unknown unit: {unit!r}")
    u = unit.lower()
    if u in _WEIGHT:
        return "g", _WEIGHT[u]
    if u in _VOLUME:
        return "ml", _VOLUME[u]
    if u == "each":
        return "each", Decimal(1)
    raise ValueError(f"unknown unit: {unit!r}")


def _display(amount, base):
    """Round and format a scaled base-unit amount -> (qty, unit)."""
    if base == "each":
        if amount > 0:
            return max(1, _ceil(amount)), "each"
        return 0, "each"
    if amount >= 1000:  # R3: decided before rounding
        big = "kg" if base == "g" else "l"
        return float(_round(amount / 1000, 2)), big
    if amount < 10:  # R2
        r = _round(amount, 1)
    else:
        r = _round(amount, 0)
    if r == r.to_integral_value():  # R5
        return int(r), base
    return float(r), base


def scale(recipe, bottles, bottle_ml=148, waste=0.10, pot_ml=8000):
    with localcontext() as ctx:
        ctx.prec = _PREC
        return _scale(recipe, bottles, bottle_ml, waste, pot_ml)


def _scale(recipe, bottles, bottle_ml, waste, pot_ml):
    # ---- validation (V1) ----
    if isinstance(bottles, bool) or not isinstance(bottles, int):
        raise ValueError("bottles must be an int")
    if bottles < 1:
        raise ValueError("bottles must be at least 1")
    bottle_d = _num(bottle_ml, "bottle_ml")
    if bottle_d <= 0:
        raise ValueError("bottle_ml must be above 0")
    waste_d = _num(waste, "waste")
    if waste_d < 0:
        raise ValueError("waste must not be below 0")
    pot_d = _num(pot_ml, "pot_ml")
    if pot_d <= 0:
        raise ValueError("pot_ml must be above 0")
    if not isinstance(recipe, dict):
        raise ValueError("recipe must be a dict")
    if "yield_ml" not in recipe:
        raise ValueError("recipe needs yield_ml")
    yield_d = _num(recipe["yield_ml"], "yield_ml")
    if yield_d <= 0:
        raise ValueError("yield_ml must be above 0")
    ingredients = recipe.get("ingredients")
    if not ingredients:
        raise ValueError("ingredient list must not be empty")

    parsed = []  # (name, base_unit, base_amount_unscaled, acid_amount, is_acid)
    for ing in ingredients:
        if not isinstance(ing, dict):
            raise ValueError("each ingredient must be a dict")
        qty = _num(ing.get("qty"), "qty")
        if qty < 0:
            raise ValueError("qty must not be below 0")
        base, mult = _unit_info(ing.get("unit"))
        amount = qty * mult
        if base == "each":
            each_g = ing.get("each_g")
            each_g = _DEFAULT_EACH_G if each_g is None else _num(each_g, "each_g")
            acid_amount = qty * each_g
        else:
            acid_amount = amount  # 1 g == 1 ml (A1)
        parsed.append((ing.get("name"), base, amount, acid_amount,
                       ing.get("acid") is True))

    # ---- scaling (S1-S3) ----
    target = Decimal(bottles) * bottle_d * (1 + waste_d)
    factor = target / yield_d
    batches = max(1, _ceil(target / pot_d))

    out_ings, out_batch = [], []
    for name, base, amount, _, _ in parsed:
        scaled = amount * factor
        q, u = _display(scaled, base)
        out_ings.append({"name": name, "qty": q, "unit": u})
        q, u = _display(scaled / batches, base)
        out_batch.append({"name": name, "qty": q, "unit": u})

    # ---- acidity (A1-A5) ----
    total = sum((p[3] for p in parsed), Decimal(0))
    acid = sum((p[3] for p in parsed if p[4]), Decimal(0))
    acid_ratio = float(_round(acid / total, 3)) if total > 0 else 0.0

    warnings = []
    ph = recipe.get("ph")
    if ph is not None:
        ph_d = _num(ph, "ph")
        if ph_d > Decimal("4.6"):
            warnings.append("ph_unsafe")
        elif ph_d > Decimal("4.2"):
            warnings.append("ph_margin")
    elif acid_ratio < 0.25:
        warnings.append("untested_low_acid")
    if batches > 1:
        warnings.append("split_batches")
    warnings.sort()

    return {
        "factor": float(_round(factor, 4)),
        "target_ml": float(_round(target, 1)),
        "batches": batches,
        "ingredients": out_ings,
        "per_batch": out_batch,
        "acid_ratio": acid_ratio,
        "warnings": warnings,
    }
