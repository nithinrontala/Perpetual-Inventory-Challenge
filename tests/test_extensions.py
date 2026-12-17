import tempfile
import unittest
from pathlib import Path

from perpetual_inventory.demand_forecasting import (
    PurePythonGBDTRegressor,
    run_demand_forecasting_suite,
)
from perpetual_inventory.model_ladder import PurePythonTFTLite, run_model_ladder
from perpetual_inventory.optimization_extensions import (
    DEFAULT_ASSOCIATES,
    estimate_category_aware_values,
    required_skill,
    run_optimization_extensions,
    schedule_with_associates_and_routing,
)
from perpetual_inventory.simulation_analysis import run_simulator_ablations
from perpetual_inventory.simulator import SimulationConfig
from perpetual_inventory.statistical_analysis import run_statistical_suite
from perpetual_inventory.value_model import RiskCandidate, ValueAssumptions


class SimulationAblationTests(unittest.TestCase):
    def test_disabling_theft_reduces_material_gap_rate(self):
        cfg = SimulationConfig(seed=7, weeks=4, sku_count=40)
        ablations = {row.scenario: row for row in run_simulator_ablations(cfg)}
        self.assertGreaterEqual(
            ablations["Baseline (all mechanisms)"].material_gap_fraction,
            ablations["No theft (theft_rate_multiplier=0)"].material_gap_fraction,
        )


class StatisticalSuiteTests(unittest.TestCase):
    def test_statistical_suite_runs_and_returns_valid_calibration_and_conformal(self):
        cfg = SimulationConfig(seed=42, simulation_days=140, sku_count=60, theft_rate_multiplier=0.5)
        report = run_statistical_suite(cfg, test_days=20)
        self.assertEqual(len(report.dispersions), 10)
        self.assertEqual(len(report.calibration_impacts), 3)
        self.assertGreater(report.field_experiment_design["stores_per_arm"], 0)
        self.assertGreaterEqual(report.conformal.empirical_coverage, 0.0)
        self.assertLessEqual(report.conformal.empirical_coverage, 1.0)
        self.assertEqual(len(report.reconciliation), 2)


class DemandForecastingTests(unittest.TestCase):
    def test_pure_python_gbdt_learns_step_function(self):
        rows = [[0.0, 1.0], [0.2, 1.0], [1.0, 1.0], [1.2, 1.0]] * 15
        targets = [0.0, 0.0, 4.0, 4.0] * 15
        reg = PurePythonGBDTRegressor(n_trees=8, learning_rate=0.25, max_depth=2)
        reg.fit(rows, targets)
        self.assertLess(reg.predict([0.1, 1.0]), 1.5)
        self.assertGreater(reg.predict([1.1, 1.0]), 2.5)

    def test_demand_forecasting_suite_produces_all_models(self):
        cfg = SimulationConfig(seed=11, simulation_days=75, sku_count=20)
        report = run_demand_forecasting_suite(cfg, test_days=14)
        names = [b.model for b in report.benchmarks]
        self.assertIn("Croston", names)
        self.assertIn("SBA (Syntetos-Boylan)", names)
        self.assertIn("TSB", names)
        self.assertIn("GBDT (censoring-aware)", names)


class ModelLadderTests(unittest.TestCase):
    def test_tft_lite_weights_sum_to_one(self):
        tft = PurePythonTFTLite()
        attn = tft.temporal_attention()
        self.assertEqual(len(attn), 7)
        self.assertAlmostEqual(sum(w for _, w in attn), 1.0, places=5)

    def test_model_ladder_runs_end_to_end(self):
        cfg = SimulationConfig(seed=19, simulation_days=140, sku_count=60, theft_rate_multiplier=0.5)
        report = run_model_ladder(cfg, test_days=14, top_k=10)
        models = [row.model for row in report.ladder]
        self.assertIn("DLinear check (Zeng et al.)", models)
        self.assertIn("TFT-lite (VSN + attention)", models)
        self.assertIn("Bayesian HMM filter (state-est)", models)
        self.assertEqual(len(report.horizons), 3)


class OptimizationExtensionTests(unittest.TestCase):
    def test_associate_skill_routing_respects_skills_and_reduces_walk(self):
        cands = [
            RiskCandidate("S1", "Health & Beauty", "A10", "A", 2.0, 1.0, 3.0, 0.8, 10),
            RiskCandidate("S2", "Meat & Seafood", "A02", "A", 2.0, 1.0, 3.0, 0.8, 10),
            RiskCandidate("S3", "Fresh Produce", "A01", "A", 2.0, 1.0, 3.0, 0.8, 89),
        ]
        assump = ValueAssumptions()
        vals = estimate_category_aware_values(cands, assump)
        summary = schedule_with_associates_and_routing(vals, assump, DEFAULT_ASSOCIATES)
        self.assertEqual(summary.assigned_counts, 3)
        self.assertEqual(summary.required_selected, 1)
        self.assertLessEqual(summary.routed_walk_distance, summary.unrouted_walk_distance)
        self.assertEqual(required_skill("Health & Beauty"), "locked_case")
        self.assertEqual(required_skill("Meat & Seafood"), "service_counter")

    def test_optimization_extensions_generate_pareto_frontier(self):
        cfg = SimulationConfig(seed=42, simulation_days=110, sku_count=30)
        report = run_optimization_extensions(cfg, test_days=14, top_k=10)
        self.assertGreaterEqual(len(report.pareto_frontier), 3)
        caps = [p.daily_minutes_cap for p in report.pareto_frontier]
        self.assertEqual(caps, sorted(caps))


if __name__ == "__main__":
    unittest.main()
