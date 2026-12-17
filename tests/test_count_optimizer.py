import importlib.util
import unittest

from perpetual_inventory.count_optimizer import (
    build_compliance_plan,
    build_greedy_plan,
    build_ranked_plan,
    solve_cp_sat,
    solve_milp,
)
from perpetual_inventory.gap_model import RiskCandidate
from perpetual_inventory.value_model import (
    CountValue,
    ValueAssumptions,
    estimate_count_value,
)


def _item(
    sku_id: str,
    aisle_id: str,
    count_minutes: float,
    net_value: float,
    days_since_last_count: int = 0,
) -> CountValue:
    labour_cost = count_minutes * 0.1
    return CountValue(
        sku_id=sku_id,
        category="Packaged Grocery",
        aisle_id=aisle_id,
        abc_class="A",
        count_minutes=count_minutes,
        demand_prior=2.0,
        unit_margin=1.0,
        gap_probability=0.5,
        days_since_last_count=days_since_last_count,
        expected_gross_benefit=net_value + labour_cost,
        item_labour_cost=labour_cost,
        net_item_value=net_value,
    )


class CountValueTests(unittest.TestCase):
    def test_hand_calculable_expected_value_charges_item_labour_once(self):
        candidate = RiskCandidate(
            sku_id="SKU_1",
            category="Packaged Grocery",
            aisle_id="A01",
            abc_class="A",
            count_minutes=2.0,
            demand_prior=2.0,
            unit_margin=1.0,
            gap_probability=0.4,
            days_since_last_count=10,
        )
        assumptions = ValueAssumptions(
            phantom_gap_share=0.5,
            recovery_probability=0.7,
            remaining_impact_days=3.5,
            labour_cost_per_minute=0.35,
        )

        value = estimate_count_value(candidate, assumptions)

        self.assertAlmostEqual(value.expected_gross_benefit, 0.98)
        self.assertAlmostEqual(value.item_labour_cost, 0.70)
        self.assertAlmostEqual(value.net_item_value, 0.28)

    def test_rejects_invalid_probability_and_count_age(self):
        candidate = RiskCandidate(
            sku_id="SKU_1",
            category="Packaged Grocery",
            aisle_id="A01",
            abc_class="A",
            count_minutes=2.0,
            demand_prior=2.0,
            unit_margin=1.0,
            gap_probability=1.2,
            days_since_last_count=10,
        )
        with self.assertRaisesRegex(ValueError, "probability"):
            estimate_count_value(candidate, ValueAssumptions())


class GreedyPlanTests(unittest.TestCase):
    def setUp(self):
        self.assumptions = ValueAssumptions(
            labour_cost_per_minute=0.1,
            aisle_setup_minutes=2.0,
            daily_capacity_minutes=5.0,
            horizon_days=2,
            compliance_days=90,
        )
        self.items = [
            _item("DUE", "A", 3.0, 4.0, days_since_last_count=89),
            _item("SAME_AISLE", "A", 3.0, 3.0),
            _item("OTHER_AISLE", "B", 3.0, 2.0),
        ]

    def test_compliance_plan_contains_no_discretionary_counts(self):
        plan = build_compliance_plan(self.items, self.assumptions)

        self.assertEqual(plan.method, "Compliance only")
        self.assertEqual(plan.status, "FEASIBLE")
        self.assertEqual(plan.selected, (("DUE", 0),))
        self.assertEqual(plan.required_items, 1)
        self.assertEqual(plan.required_items_selected, 1)

    def test_greedy_plan_respects_capacity_setup_and_compliance(self):
        plan = build_greedy_plan(self.items, self.assumptions)

        selected = dict((sku_id, day) for sku_id, day in plan.selected)
        self.assertEqual(plan.status, "FEASIBLE")
        self.assertEqual(selected["DUE"], 0)
        self.assertIn("SAME_AISLE", selected)
        self.assertNotIn("OTHER_AISLE", selected)
        self.assertEqual(plan.required_items, 1)
        self.assertEqual(plan.required_items_selected, 1)
        selected_skus = [sku_id for sku_id, _ in plan.selected]
        self.assertEqual(len(selected_skus), len(set(selected_skus)))
        self.assertTrue(
            all(day.total_minutes <= self.assumptions.daily_capacity_minutes for day in plan.daily)
        )
        self.assertEqual(plan.daily[0].setup_minutes, 2.0)
        self.assertAlmostEqual(plan.objective_value, 6.6)

    def test_ranked_random_plan_is_reproducible(self):
        first = build_ranked_plan(
            self.items, self.assumptions, priority="random", seed=3
        )
        second = build_ranked_plan(
            self.items, self.assumptions, priority="random", seed=3
        )

        self.assertEqual(first.selected, second.selected)

    def test_reports_infeasible_when_required_count_cannot_fit(self):
        items = [_item("DUE", "A", 4.0, 2.0, 89)]

        plan = build_greedy_plan(items, self.assumptions)

        self.assertEqual(plan.status, "INFEASIBLE")
        self.assertIn("cannot fit", plan.message)


_HAS_SOLVERS = (
    importlib.util.find_spec("ortools") is not None
    and importlib.util.find_spec("scipy") is not None
)


@unittest.skipUnless(_HAS_SOLVERS, "install requirements-optimization.txt")
class ExactSolverTests(unittest.TestCase):
    def setUp(self):
        self.assumptions = ValueAssumptions(
            labour_cost_per_minute=0.1,
            aisle_setup_minutes=2.0,
            daily_capacity_minutes=5.0,
            horizon_days=2,
            compliance_days=90,
        )
        self.items = [
            _item("DUE", "A", 3.0, 4.0, days_since_last_count=89),
            _item("SAME_AISLE", "A", 3.0, 3.0),
            _item("OTHER_AISLE", "B", 3.0, 2.0),
        ]

    def test_cp_sat_matches_hand_solved_plan(self):
        plan = solve_cp_sat(self.items, self.assumptions, time_limit_seconds=5)

        self.assertEqual(plan.status, "OPTIMAL")
        self.assertEqual(set(plan.selected), {("DUE", 0), ("SAME_AISLE", 1)})
        self.assertEqual(plan.required_items_selected, 1)
        self.assertAlmostEqual(plan.objective_value, 6.6)

    def test_highs_milp_matches_hand_solved_plan(self):
        plan = solve_milp(self.items, self.assumptions, time_limit_seconds=5)

        self.assertEqual(plan.status, "OPTIMAL")
        self.assertEqual(set(plan.selected), {("DUE", 0), ("SAME_AISLE", 1)})
        self.assertEqual(plan.required_items_selected, 1)
        self.assertAlmostEqual(plan.objective_value, 6.6)

    def test_exact_solvers_report_compliance_infeasibility(self):
        impossible = [_item("TOO_LONG", "A", 4.0, 2.0, days_since_last_count=89)]

        cp_plan = solve_cp_sat(impossible, self.assumptions, time_limit_seconds=5)
        milp_plan = solve_milp(impossible, self.assumptions, time_limit_seconds=5)

        self.assertEqual(cp_plan.status, "INFEASIBLE")
        self.assertEqual(milp_plan.status, "INFEASIBLE")


if __name__ == "__main__":
    unittest.main()
