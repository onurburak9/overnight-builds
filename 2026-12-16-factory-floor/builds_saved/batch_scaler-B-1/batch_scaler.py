"""Scale a hot sauce recipe to a number of bottles and check acidity (Spec T3)."""
import math
import numbers
from decimal import Decimal, ROUND_HALF_UP

_WEIGHT = {"g": 1, "kg": 1000, "oz": 28.35}
_VOLUME = {"ml": 1, "l": 1000, "tsp": 5, "tbsp": 15, "cup": 240}
_DEFAULT_EACH_G = 15
_REL_EPS = 1e-12  # relative tolerance for float noise in ceilings only


def _round_half_up(x, ndigits):
    """Round half away from zero (R1), on the shortest repr of the float."""
    q = Decimal(1).scaleb(-ndigits)
    return float(Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_UP))


def _is_number(x):
    if isinstance(x, bool) or not isinstance(x, numbers.Real):
        return False
    return math.isfinite(float(x))


def _ceil(x):
    """Ceiling that ignores float noise only (relative 1e-12), e.g. 2.0000000000000004 -> 2."""
    return math.ceil(x - abs(x) * _REL_EPS)


def _base(unit):
    if not isinstance(unit, str):
        raise ValueError("unit must be a string: %r" % (unit,))
    u = unit.lower()
    if u in _WEIGHT:
        return "g", _WEIGHT[u]
    if u in _VOLUME:
        return "ml", _VOLUME[u]
    if u == "each":
        return "each", 1
    raise ValueError("unknown unit: %r" % (unit,))


def _display(amount, base):
    if base == "each":
        if amount <= 0:
            return 0, "each"
        return max(1, _ceil(amount)), "each"
    if amount >= 1000:
        return _round_half_up(amount / 1000, 2), ("kg" if base == "g" else "l")
    v = _round_half_up(amount, 1 if amount < 10 else 0)
    if v == int(v):
        return int(v), base
    return v, base


def scale(recipe, bottles, bottle_ml=148, waste=0.10, pot_ml=8000):
    # ---- validation (V1)
    if isinstance(bottles, bool) or not isinstance(bottles, int) or bottles < 1:
        raise ValueError("bottles must be an int >= 1")
    if not _is_number(bottle_ml) or bottle_ml <= 0:
        raise ValueError("bottle_ml must be above 0")
    if not _is_number(waste) or waste < 0:
        raise ValueError("waste must be >= 0")
    if not _is_number(pot_ml) or pot_ml <= 0:
        raise ValueError("pot_ml must be above 0")
    bottles, bottle_ml, waste, pot_ml = int(bottles), float(bottle_ml), float(waste), float(pot_ml)
    if not isinstance(recipe, dict):
        raise ValueError("recipe must be a dict")
    yield_ml = recipe.get("yield_ml")
    if not _is_number(yield_ml) or yield_ml <= 0:
        raise ValueError("yield_ml must be above 0")
    yield_ml = float(yield_ml)
    ings = recipe.get("ingredients")
    if not isinstance(ings, (list, tuple)) or not ings:
        raise ValueError("ingredients must be a non-empty list")

    items = []  # (name, base, base_qty, acid_amount, is_acid)
    for ing in ings:
        if not isinstance(ing, dict):
            raise ValueError("ingredient must be a dict")
        base, mult = _base(ing.get("unit"))
        qty = ing.get("qty")
        if not _is_number(qty) or qty < 0:
            raise ValueError("qty must be a number >= 0")
        qty = float(qty)
        base_qty = qty * mult
        if base == "each":
            each_g = ing.get("each_g", _DEFAULT_EACH_G)
            if not _is_number(each_g) or each_g < 0:
                raise ValueError("each_g must be a number >= 0")
            acid_amt = qty * float(each_g)
        else:
            acid_amt = base_qty
        items.append((ing.get("name"), base, base_qty, acid_amt, ing.get("acid") is True))

    ph = recipe.get("ph")
    if ph is not None and not _is_number(ph):
        raise ValueError("ph must be a number")
    if ph is not None:
        ph = float(ph)

    # ---- scaling (S1-S3)
    target_ml = bottles * bottle_ml * (1 + waste)
    factor = target_ml / yield_ml
    batches = max(1, _ceil(target_ml / pot_ml))

    out_ings, per_batch = [], []
    for name, base, base_qty, _, _ in items:
        scaled = base_qty * factor
        q, u = _display(scaled, base)
        out_ings.append({"name": name, "qty": q, "unit": u})
        q, u = _display(scaled / batches, base)
        per_batch.append({"name": name, "qty": q, "unit": u})

    # ---- acidity (A1-A5)
    total = sum(i[3] for i in items)
    acid_sum = sum(i[3] for i in items if i[4])
    acid_ratio = _round_half_up(acid_sum / total if total > 0 else 0.0, 3)

    warnings = []
    if ph is not None:
        if ph > 4.6:
            warnings.append("ph_unsafe")
        elif ph > 4.2:
            warnings.append("ph_margin")
    elif acid_ratio < 0.25:
        warnings.append("untested_low_acid")
    if batches > 1:
        warnings.append("split_batches")

    return {
        "factor": _round_half_up(factor, 4),
        "target_ml": _round_half_up(target_ml, 1),
        "batches": batches,
        "ingredients": out_ings,
        "per_batch": per_batch,
        "acid_ratio": acid_ratio,
        "warnings": sorted(warnings),
    }
