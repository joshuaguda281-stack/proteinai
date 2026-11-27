"""Production cost, revenue, break-even and sensitivity. Plain arithmetic, no AI.

Money is whole minor units (cents). Calculations use exact fractions and round once, half up, at the end,
so there is no floating-point drift. Every input comes from the farmer. Nothing here estimates a price or a yield.
"""
from dataclasses import dataclass, field
from fractions import Fraction

SENSITIVITY_STEPS = (-20, -10, 0, 10, 20)  # percent changes tried for price and for yield


@dataclass(frozen=True)
class CostLine:
    category: str
    amount_minor: int
    basis: str = "total"  # "total", or "per_area" meaning per 1 unit of the plan's area (for example per acre)
    description: str = ""


@dataclass(frozen=True)
class Assumptions:
    cost_lines: list = field(default_factory=list)
    yield_per_area: float | None = None  # yield units per 1 area unit, for example kg per acre
    price_minor: int | None = None  # price per yield unit, in minor units


def round_minor(value: Fraction) -> int:
    """Round half up to a whole number."""
    return int((value * 2 + 1) // 2) if value >= 0 else -int((-value * 2 + 1) // 2)


def _fr(value) -> Fraction:
    return Fraction(str(value))


def total_cost(area: float, lines: list[CostLine]) -> Fraction:
    area_f = _fr(area)
    return sum((_fr(l.amount_minor) * area_f if l.basis == "per_area" else _fr(l.amount_minor) for l in lines), Fraction(0))


def summarise(area: float, a: Assumptions) -> dict:
    """Costs, and (when yield and price are given) revenue, margin, break-even and a sensitivity grid."""
    area_f = _fr(area)
    cost = total_cost(area, a.cost_lines)
    by_category: dict[str, Fraction] = {}
    for line in a.cost_lines:
        amount = _fr(line.amount_minor) * area_f if line.basis == "per_area" else _fr(line.amount_minor)
        by_category[line.category] = by_category.get(line.category, Fraction(0)) + amount

    out = {
        "area": area,
        "total_cost_minor": round_minor(cost),
        "cost_per_area_minor": round_minor(cost / area_f) if area_f > 0 else None,
        "cost_by_category": {k: round_minor(v) for k, v in sorted(by_category.items())},
        "total_yield": None, "revenue_minor": None, "margin_minor": None, "margin_percent": None,
        "break_even_price_minor": None, "break_even_yield_per_area": None, "sensitivity": None,
        "complete": False,
    }
    if a.yield_per_area is None or a.yield_per_area <= 0:
        return out
    total_yield = _fr(a.yield_per_area) * area_f
    out["total_yield"] = float(total_yield)
    out["break_even_price_minor"] = round_minor(cost / total_yield)  # the price per unit at which revenue equals cost
    if a.price_minor is None:
        return out

    price = _fr(a.price_minor)
    revenue = total_yield * price
    out["revenue_minor"] = round_minor(revenue)
    out["margin_minor"] = round_minor(revenue - cost)
    out["margin_percent"] = round(float((revenue - cost) / revenue * 100), 1) if revenue > 0 else None
    if price > 0 and area_f > 0:
        out["break_even_yield_per_area"] = round(float(cost / (price * area_f)), 2)
    out["sensitivity"] = [
        {
            "price_change_percent": p,
            "margins_minor": [round_minor(total_yield * (100 + y) / 100 * price * (100 + p) / 100 - cost) for y in SENSITIVITY_STEPS],
        }
        for p in SENSITIVITY_STEPS
    ]
    out["sensitivity_yield_steps"] = list(SENSITIVITY_STEPS)
    out["complete"] = True
    return out


def combine(summaries: list[dict]) -> dict:
    """Totals across enterprises. Only counts revenue and margin when every enterprise has them."""
    total_cost_m = sum(s["total_cost_minor"] for s in summaries)
    complete = bool(summaries) and all(s["complete"] for s in summaries)
    out = {"total_cost_minor": total_cost_m, "revenue_minor": None, "margin_minor": None, "complete": complete}
    if complete:
        out["revenue_minor"] = sum(s["revenue_minor"] for s in summaries)
        out["margin_minor"] = out["revenue_minor"] - total_cost_m
    return out
