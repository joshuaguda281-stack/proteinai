"""Divide a total area among enterprises. Plain arithmetic, no AI.

All maths uses whole "centi-units" (hundredths of an acre, hectare or square metre) and exact fractions,
so the parts always add up to the total with no rounding drift. The model may suggest weights, but it never
chooses areas.
"""
from dataclasses import dataclass
from fractions import Fraction

CENTI = 100  # areas are kept to two decimal places


@dataclass(frozen=True)
class Enterprise:
    key: str
    weight: float = 1.0
    min_area: float = 0.0  # in the plan's area unit


class AllocationError(ValueError):
    """The request cannot be satisfied, for example the minimum plots do not fit."""


def to_centi(value) -> int:
    """Round a decimal amount to whole hundredths, half up."""
    q = Fraction(str(value)) * CENTI
    return int((q * 2 + 1) // 2) if q >= 0 else -int((-q * 2 + 1) // 2)


def from_centi(centi: int) -> float:
    return centi / CENTI


def allocate_area(total: float, reserve_percent: float, enterprises: list[Enterprise]) -> dict:
    """Split `total` into a reserve (paths, water, buildings, buffers) and one plot per enterprise.

    Returns integer centi-units that sum exactly to the total. Raises AllocationError for impossible requests.
    """
    if not total or total <= 0:
        raise AllocationError("The total area must be above zero.")
    if not 0 <= reserve_percent < 100:
        raise AllocationError("The reserve must be from 0 to under 100 percent.")
    if not enterprises:
        raise AllocationError("Add at least one enterprise.")
    keys = [e.key for e in enterprises]
    if len(set(keys)) != len(keys):
        raise AllocationError("Each enterprise must have a different name.")
    if any(e.weight <= 0 for e in enterprises):
        raise AllocationError("Every priority must be above zero.")

    total_c = to_centi(total)
    if total_c < len(enterprises):
        raise AllocationError("The area is too small to share between that many enterprises.")
    reserve_c = to_centi(Fraction(str(total)) * Fraction(str(reserve_percent)) / 100)
    usable = total_c - reserve_c
    mins = [to_centi(e.min_area) for e in enterprises]
    if sum(mins) > usable:
        raise AllocationError("The minimum plot sizes do not fit in the usable area. Lower a minimum or the reserve.")

    remaining = usable - sum(mins)
    weights = [Fraction(str(e.weight)) for e in enterprises]
    weight_sum = sum(weights)
    exact = [remaining * w / weight_sum for w in weights]
    shares = [int(x) for x in exact]  # floor
    leftover = remaining - sum(shares)
    # Largest-remainder method: the plots with the biggest fractional part get the spare units. Ties go to the earlier one.
    order = sorted(range(len(shares)), key=lambda i: (-(exact[i] - shares[i]), i))
    for i in order[:leftover]:
        shares[i] += 1

    plots = [{"key": e.key, "area_centi": mins[i] + shares[i]} for i, e in enumerate(enterprises)]
    result = {"total_centi": total_c, "reserve_centi": reserve_c, "plots": plots}
    assert reserve_c + sum(p["area_centi"] for p in plots) == total_c  # the parts always add up
    return result
