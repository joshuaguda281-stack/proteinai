"""The land and cost calculators. These are exact arithmetic, so the tests are strict."""
import random

import pytest

from backend.ai.tools.area_allocator import AllocationError, Enterprise, allocate_area, from_centi, to_centi
from backend.ai.tools.costing import Assumptions, CostLine, combine, round_minor, summarise
from fractions import Fraction


def centi(result):
    return {p["key"]: p["area_centi"] for p in result["plots"]}


# ---------------- land allocation ----------------

def test_twenty_acres_with_a_ten_percent_reserve_split_by_weight():
    r = allocate_area(20, 10, [Enterprise("mealworms", 3), Enterprise("cowpeas", 2), Enterprise("mushrooms", 1)])
    assert from_centi(r["reserve_centi"]) == 2.0
    assert centi(r) == {"mealworms": 900, "cowpeas": 600, "mushrooms": 300}  # 18 usable acres split 3:2:1
    assert r["reserve_centi"] + sum(centi(r).values()) == r["total_centi"] == 2000


def test_parts_always_add_up_exactly_even_when_the_split_is_awkward():
    r = allocate_area(20, 10, [Enterprise("a"), Enterprise("b"), Enterprise("c")])  # 18 / 3 is exact
    assert sorted(centi(r).values()) == [600, 600, 600]
    r = allocate_area(7, 0, [Enterprise("a"), Enterprise("b"), Enterprise("c")])  # 7.00 / 3 is not
    assert sum(centi(r).values()) == 700 and sorted(centi(r).values()) == [233, 233, 234]


def test_the_sum_is_exact_for_many_random_requests():
    rng = random.Random(42)
    for _ in range(500):
        n = rng.randint(1, 6)
        total = round(rng.uniform(0.5, 500), 2)
        reserve = rng.choice([0, 5, 10, 12.5, 33.3])
        ents = [Enterprise(f"e{i}", round(rng.uniform(0.1, 9), 2), min_area=0) for i in range(n)]
        r = allocate_area(total, reserve, ents)
        assert r["reserve_centi"] + sum(p["area_centi"] for p in r["plots"]) == to_centi(total)
        assert all(p["area_centi"] >= 0 for p in r["plots"])


def test_minimum_plot_sizes_are_respected_before_weights():
    r = allocate_area(20, 10, [Enterprise("big", 10), Enterprise("small", 1, min_area=5)])
    assert centi(r)["small"] >= 500
    assert sum(centi(r).values()) == 1800


def test_impossible_requests_are_refused_with_a_clear_message():
    with pytest.raises(AllocationError, match="minimum plot sizes"):
        allocate_area(10, 10, [Enterprise("a", min_area=6), Enterprise("b", min_area=6)])
    for args in ((0, 10, [Enterprise("a")]), (-5, 10, [Enterprise("a")]), (10, -1, [Enterprise("a")]), (10, 100, [Enterprise("a")]), (10, 10, [])):
        with pytest.raises(AllocationError):
            allocate_area(*args)
    with pytest.raises(AllocationError, match="different name"):
        allocate_area(10, 10, [Enterprise("a"), Enterprise("a")])
    with pytest.raises(AllocationError, match="above zero"):
        allocate_area(10, 10, [Enterprise("a", 0)])


def test_the_result_does_not_depend_on_float_noise():
    r = allocate_area(0.1 + 0.2, 0, [Enterprise("a"), Enterprise("b")])  # 0.30000000000000004 acres
    assert r["total_centi"] == 30 and sum(centi(r).values()) == 30


# ---------------- costs ----------------

def test_costs_add_per_area_and_total_lines_without_drift():
    a = Assumptions([CostLine("seed", 150_000, "per_area"), CostLine("labour", 2_000_000, "total")])
    s = summarise(9, a)
    assert s["total_cost_minor"] == 150_000 * 9 + 2_000_000 == 3_350_000
    assert s["cost_by_category"] == {"labour": 2_000_000, "seed": 1_350_000}
    assert s["cost_per_area_minor"] == round_minor(Fraction(3_350_000, 9))
    assert s["complete"] is False and s["break_even_price_minor"] is None  # no yield given, so nothing is invented


def test_break_even_and_margin_from_the_farmers_own_numbers():
    # 9 acres, cost KES 33,500 (3,350,000 cents), yield 400 kg per acre, price KES 450 per kg (45,000 cents)
    a = Assumptions([CostLine("all", 3_350_000, "total")], yield_per_area=400, price_minor=45_000)
    s = summarise(9, a)
    assert s["total_yield"] == 3600
    assert s["revenue_minor"] == 3600 * 45_000
    assert s["margin_minor"] == 3600 * 45_000 - 3_350_000
    assert s["break_even_price_minor"] == round_minor(Fraction(3_350_000, 3600))  # about KES 9.31 per kg
    assert s["break_even_yield_per_area"] == round(3_350_000 / (45_000 * 9), 2)
    assert s["complete"] is True


def test_without_a_price_the_summary_gives_break_even_but_no_profit():
    s = summarise(9, Assumptions([CostLine("all", 3_350_000)], yield_per_area=400))
    assert s["break_even_price_minor"] is not None
    assert s["revenue_minor"] is None and s["margin_minor"] is None and s["sensitivity"] is None


def test_sensitivity_grid_centres_on_the_base_margin_and_moves_the_right_way():
    s = summarise(10, Assumptions([CostLine("all", 100_000)], yield_per_area=100, price_minor=1_000))
    grid = {row["price_change_percent"]: row["margins_minor"] for row in s["sensitivity"]}
    steps = s["sensitivity_yield_steps"]
    base = s["margin_minor"]
    assert grid[0][steps.index(0)] == base
    assert grid[20][steps.index(0)] == round_minor(Fraction(1000 * 100 * 10 * 120, 100) - 100_000)
    assert grid[-20][steps.index(-20)] < grid[-20][steps.index(0)] < grid[20][steps.index(20)]
    assert all(grid[-10][i] < grid[10][i] for i in range(5))


def test_a_loss_is_shown_as_a_negative_margin():
    s = summarise(1, Assumptions([CostLine("all", 500_000)], yield_per_area=10, price_minor=1_000))
    assert s["margin_minor"] == 10 * 1_000 - 500_000 < 0 and s["margin_percent"] < 0


def test_zero_yield_never_divides_by_zero():
    s = summarise(5, Assumptions([CostLine("all", 100)], yield_per_area=0, price_minor=10))
    assert s["break_even_price_minor"] is None and s["complete"] is False


def test_rounding_is_half_up_and_symmetric():
    assert [round_minor(Fraction(x, 2)) for x in (1, 3, 5)] == [1, 2, 3]
    assert [round_minor(Fraction(-x, 2)) for x in (1, 3, 5)] == [-1, -2, -3]


def test_totals_only_claim_a_margin_when_every_enterprise_has_complete_inputs():
    full = summarise(2, Assumptions([CostLine("all", 100)], yield_per_area=10, price_minor=50))
    partial = summarise(2, Assumptions([CostLine("all", 100)]))
    assert combine([full, full])["margin_minor"] == 2 * full["margin_minor"]
    assert combine([full, partial])["margin_minor"] is None and combine([full, partial])["total_cost_minor"] == 200
    assert combine([])["complete"] is False
