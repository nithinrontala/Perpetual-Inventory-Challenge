import csv
import sys
import tempfile
import types
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from perpetual_inventory.demand_analysis import ForecastMetrics, analyze_panel
from perpetual_inventory.import_m5 import _download_m5_sales_csv, _find_sales_csv
from perpetual_inventory.m5 import load_m5_series, write_m5_panel
from perpetual_inventory.simulation_analysis import ErrorSummary, analyze_simulation
from perpetual_inventory.simulator import SimulationConfig


class M5ImportTests(unittest.TestCase):
    def test_find_sales_csv_requires_one_exact_match(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            nested = root / "competition"
            nested.mkdir()
            source = nested / "sales_train_validation.csv"
            source.touch()

            self.assertEqual(_find_sales_csv(root), source)
            (root / "second").mkdir()
            (root / "second" / source.name).touch()
            with self.assertRaises(ValueError):
                _find_sales_csv(root)

    def test_find_sales_csv_reports_missing_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            with self.assertRaises(FileNotFoundError):
                _find_sales_csv(Path(temporary_directory))

    def test_kagglehub_download_resolves_competition_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "m5" / "sales_train_validation.csv"
            source.parent.mkdir()
            source.touch()
            kagglehub = types.ModuleType("kagglehub")
            kagglehub.competition_download = Mock(return_value=str(root))

            with patch.dict(sys.modules, {"kagglehub": kagglehub}):
                result = _download_m5_sales_csv()

            self.assertEqual(result, source)
            kagglehub.competition_download.assert_called_once_with(
                "m5-forecasting-accuracy"
            )

    def test_imports_stratified_deterministic_recent_history(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            source = Path(temporary_directory) / "sales.csv"
            with source.open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(
                    ["id", "item_id", "dept_id", "cat_id", "store_id", "state_id"]
                    + [f"d_{day}" for day in range(1, 15)]
                )
                categories = (
                    ("FOODS", "F"),
                    ("HOBBIES", "H"),
                    ("HOUSEHOLD", "X"),
                )
                for category, prefix in categories:
                    for index in range(4):
                        writer.writerow(
                            [
                                f"{prefix}{index}_CA_1_validation",
                                f"{prefix}{index}",
                                f"{prefix}_1",
                                category,
                                "CA_1",
                                "CA",
                            ]
                            + list(range(index, index + 14))
                        )

            first = load_m5_series(
                source, store_id="CA_1", max_skus=6, history_days=7, seed=9
            )
            second = load_m5_series(
                source, store_id="CA_1", max_skus=6, history_days=7, seed=9
            )
            output = Path(temporary_directory) / "daily.csv"
            row_count = write_m5_panel(output, first)

            self.assertEqual(first, second)
            self.assertEqual(len(first), 6)
            self.assertEqual(
                {item.category for item in first},
                {"FOODS", "HOBBIES", "HOUSEHOLD"},
            )
            self.assertTrue(all(len(item.sales_units) == 7 for item in first))
            self.assertEqual(row_count, 42)
            with output.open(newline="", encoding="utf-8") as file:
                self.assertEqual(len(list(csv.DictReader(file))), 42)


class DemandAnalysisTests(unittest.TestCase):
    def test_rolling_analysis_returns_metrics_and_category_statistics(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            panel = Path(temporary_directory) / "panel.csv"
            with panel.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=("store_id", "sku_id", "category", "date", "sales_units"),
                )
                writer.writeheader()
                for sku_id, multiplier in (("SKU_A", 1), ("SKU_B", 2)):
                    for day in range(35):
                        writer.writerow(
                            {
                                "store_id": "CA_1",
                                "sku_id": sku_id,
                                "category": "FOODS",
                                "date": (
                                    date(2011, 1, 1) + timedelta(days=day)
                                ).isoformat(),
                                "sales_units": (day % 7) * multiplier,
                            }
                        )

            categories, metrics = analyze_panel(panel, test_days=7)

        self.assertEqual(categories["FOODS"]["sku_count"], 2)
        self.assertEqual(categories["FOODS"]["observations"], 70)
        self.assertEqual(metrics["forecast_observations"], 14)
        self.assertIsInstance(metrics["seasonal_naive_7"], ForecastMetrics)
        self.assertEqual(metrics["seasonal_naive_7"].mae, 0)
        self.assertEqual(metrics["seasonal_naive_7"].wape, 0)
        self.assertGreater(metrics["pinball_q90"], 0)
        self.assertEqual(
            sum(categories["FOODS"]["adi_cv2_quadrants"].values()),
            categories["FOODS"]["sku_count"],
        )

    def test_rejects_unsorted_daily_series(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            panel = Path(temporary_directory) / "panel.csv"
            with panel.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=("sku_id", "category", "date", "sales_units"),
                )
                writer.writeheader()
                for day in list(range(8)) + [6]:
                    writer.writerow(
                        {
                            "sku_id": "SKU_A",
                            "category": "FOODS",
                            "date": f"2011-01-{day + 1:02d}",
                            "sales_units": day % 2,
                        }
                    )

            with self.assertRaises(ValueError):
                analyze_panel(panel, test_days=1)


class SimulationAnalysisTests(unittest.TestCase):
    def test_reports_oracle_censoring_comparison_separately(self):
        config = SimulationConfig(
            seed=21,
            weeks=4,
            sku_count=20,
            theft_rate_multiplier=0,
            spoilage_rate_multiplier=0,
            receiving_error_probability=0,
            mis_scan_probability=0,
            dsd_receipt_probability=0,
            misplaced_probability=0,
        )

        categories, summary = analyze_simulation(config, test_days=7)

        self.assertEqual(summary["skus"], 20)
        self.assertEqual(summary["train_days"], 21)
        self.assertEqual(summary["test_days"], 7)
        self.assertIsInstance(summary["raw_sales_training"], ErrorSummary)
        self.assertIsInstance(summary["uncensored_only_oracle"], ErrorSummary)
        self.assertGreaterEqual(summary["censoring_fraction"], 0)
        self.assertGreaterEqual(summary["material_gap_fraction"], 0)
        self.assertEqual(sum(value["sku_count"] for value in categories.values()), 20)


if __name__ == "__main__":
    unittest.main()
