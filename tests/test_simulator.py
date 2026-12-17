import csv
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from perpetual_inventory.m5 import M5_START_DATE
from perpetual_inventory.simulator import (
    OBSERVED_COLUMNS,
    TRUTH_COLUMNS,
    SimulationConfig,
    generate_panel,
    write_panel,
)


class SimulatorTests(unittest.TestCase):
    @staticmethod
    def _write_m5_sample(path: Path) -> dict[str, tuple[str, tuple[int, ...]]]:
        values = {
            "FOOD_ITEM": ("FOODS", (1, 2, 1, 3, 0, 2, 4, 1, 2)),
            "HOBBY_ITEM": ("HOBBIES", (0, 1, 2, 1, 3, 2, 1, 0, 4)),
            "HOME_ITEM": ("HOUSEHOLD", (2, 1, 0, 3, 1, 2, 1, 4, 0)),
        }
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(
                ["item_id", "cat_id", "store_id"]
                + [f"d_{day}" for day in range(1, 10)]
            )
            for sku_id, (category, sales) in values.items():
                writer.writerow([sku_id, category, "CA_1", *sales])
        return values

    def test_seed_reproduces_both_panels(self):
        config = SimulationConfig(seed=17, weeks=1, sku_count=20)

        first_observed, first_truth = generate_panel(config)
        second_observed, second_truth = generate_panel(config)

        self.assertEqual(first_observed, second_observed)
        self.assertEqual(first_truth, second_truth)
        self.assertTrue(
            all(row["demand_source"] == "synthetic_poisson" for row in first_observed)
        )

    def test_explicit_simulation_days_override_week_count(self):
        config = SimulationConfig(weeks=1, simulation_days=10, sku_count=3)
        observed, truth = generate_panel(config)

        self.assertEqual(config.day_count, 10)
        self.assertEqual(len(observed), 30)
        self.assertEqual(len(truth), 30)
        self.assertEqual(observed[-1]["date"], "2024-01-10")

    def test_count_reconciles_book_and_truth_and_exposes_only_count_labels(self):
        observed, truth = generate_panel(
            SimulationConfig(seed=42, weeks=2, sku_count=20)
        )

        self.assertTrue(any(row["cycle_count_event"] for row in observed))
        for observed_row, truth_row in zip(observed, truth):
            self.assertEqual(
                observed_row["cycle_count_event"],
                truth_row["gap_label_at_count"] is not None,
            )
            self.assertEqual(
                observed_row["cycle_count_event"],
                truth_row["signed_gap_label_at_count"] is not None,
            )
            if observed_row["cycle_count_event"]:
                self.assertEqual(
                    observed_row["book_on_hand_end"],
                    truth_row["true_on_hand_pre_count"],
                )
                self.assertEqual(
                    observed_row["count_adjustment_units"],
                    -truth_row["gap_units_pre_count"],
                )
            else:
                self.assertIsNone(observed_row["count_adjustment_units"])

    def test_inventory_truth_never_becomes_negative(self):
        _, truth = generate_panel(
            SimulationConfig(seed=91, weeks=4, sku_count=40)
        )

        self.assertTrue(all(row["true_on_hand_pre_count"] >= 0 for row in truth))

    def test_event_rates_can_be_disabled_for_ablation(self):
        config = SimulationConfig(
            seed=5,
            weeks=1,
            sku_count=20,
            theft_rate_multiplier=0,
            spoilage_rate_multiplier=0,
            receiving_error_probability=0,
            mis_scan_probability=0,
            dsd_receipt_probability=0,
            misplaced_probability=0,
            promotion_probability=0,
            ad_probability=0,
            display_probability=0,
            return_probability=0,
            transfer_probability=0,
            ecommerce_pick_probability=0,
            forced_zero_out_probability=0,
            shrink_regime_day=None,
            receiving_regime_day=None,
        )
        observed, truth = generate_panel(config)

        self.assertTrue(all(row["theft_units"] == 0 for row in truth))
        self.assertTrue(all(row["spoilage_units"] == 0 for row in truth))
        self.assertTrue(all(row["misplaced_stock"] == 0 for row in truth))
        self.assertTrue(all(row["promo_flag"] == 0 for row in observed))
        self.assertTrue(all(row["ad_flag"] == 0 for row in observed))
        self.assertTrue(all(row["display_flag"] == 0 for row in observed))
        self.assertTrue(all(row["gap_units_pre_count"] == 0 for row in truth))

    def test_inventory_transition_accounts_for_return_transfer_and_pick_streams(self):
        config = SimulationConfig(
            seed=31,
            weeks=3,
            sku_count=20,
            theft_rate_multiplier=10,
            spoilage_rate_multiplier=10,
            receiving_error_probability=1,
            mis_scan_probability=1,
            dsd_receipt_probability=1,
            misplaced_probability=0,
            promotion_probability=0,
            ad_probability=0,
            display_probability=0,
            return_probability=1,
            return_error_probability=1,
            transfer_probability=1,
            transfer_error_probability=1,
            ecommerce_pick_probability=1,
            ecommerce_pick_error_probability=1,
            forced_zero_out_probability=1,
        )
        observed, truth = generate_panel(config)
        observed_by_sku: dict[str, list[dict[str, int | str | None]]] = {}
        truth_by_sku: dict[str, list[dict[str, int | str | None]]] = {}
        for observed_row, truth_row in zip(observed, truth):
            observed_by_sku.setdefault(str(observed_row["sku_id"]), []).append(
                observed_row
            )
            truth_by_sku.setdefault(str(truth_row["sku_id"]), []).append(truth_row)

        self.assertTrue(any(row["actual_return_units"] for row in truth))
        self.assertTrue(any(row["actual_transfer_units"] for row in truth))
        self.assertTrue(any(row["actual_ecommerce_pick_units"] for row in truth))

        for sku_id, observed_rows in observed_by_sku.items():
            truth_rows = truth_by_sku[sku_id]
            for previous_observed, previous_truth, current_observed, current_truth in zip(
                observed_rows,
                truth_rows,
                observed_rows[1:],
                truth_rows[1:],
            ):
                expected_true = (
                    int(previous_truth["true_on_hand_pre_count"])
                    + int(current_truth["actual_receipt_units"])
                    + int(current_truth["actual_return_units"])
                    + int(current_truth["actual_transfer_units"])
                    - int(current_truth["theft_units"])
                    - int(current_truth["spoilage_units"])
                    - int(current_truth["true_sales_units"])
                    - int(current_truth["actual_ecommerce_pick_units"])
                )
                self.assertEqual(current_truth["true_on_hand_pre_count"], expected_true)

                expected_book = (
                    int(previous_observed["book_on_hand_end"])
                    + int(current_observed["receipt_units_recorded"])
                    + int(current_observed["return_units_recorded"])
                    + int(current_observed["transfer_units_recorded"])
                    - int(current_observed["pos_sales_units"])
                    - int(current_observed["ecommerce_pick_units_recorded"])
                )
                self.assertEqual(
                    current_observed["negative_on_hand"], int(expected_book < 0)
                )
                forced_zero_out = int(current_observed["forced_zero_out"])
                self.assertEqual(forced_zero_out, int(expected_book < 0))
                self.assertEqual(
                    current_observed["forced_zero_out_units"],
                    max(0, -expected_book),
                )
                self.assertEqual(
                    current_observed["book_on_hand_pre_count"],
                    0 if forced_zero_out else expected_book,
                )

    def test_m5_sales_drive_simulated_demand_without_lookahead(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            source_path = Path(temporary_directory) / "m5.csv"
            source_items = self._write_m5_sample(source_path)
            config = SimulationConfig(
                seed=23,
                weeks=1,
                sku_count=3,
                demand_source_csv=str(source_path),
                demand_warmup_days=2,
            )
            observed, truth = generate_panel(config)
            repeated_observed, repeated_truth = generate_panel(config)

            self.assertEqual(observed, repeated_observed)
            self.assertEqual(truth, repeated_truth)
            source_by_simulated_id = {
                f"M5_CA_1_{sku_id}": (category, sales)
                for sku_id, (category, sales) in source_items.items()
            }
            for row_index, (observed_row, truth_row) in enumerate(
                zip(observed, truth)
            ):
                category, sales = source_by_simulated_id[observed_row["sku_id"]]
                source_day = config.demand_warmup_days + row_index // config.sku_count
                self.assertEqual(observed_row["demand_source"], "m5_observed_sales_proxy")
                self.assertEqual(truth_row["demand_source"], "m5_observed_sales_proxy")
                self.assertEqual(observed_row["demand_source_category"], category)
                self.assertEqual(truth_row["true_demand_units"], sales[source_day])
                self.assertEqual(
                    observed_row["demand_source_date"],
                    (M5_START_DATE + timedelta(days=source_day)).isoformat(),
                )
                self.assertEqual(
                    observed_row["avg_daily_demand_prior"],
                    round(sum(sales[: config.demand_warmup_days]) / config.demand_warmup_days, 4),
                )

    def test_m5_source_must_cover_warmup_and_simulation_days(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            source_path = Path(temporary_directory) / "m5.csv"
            self._write_m5_sample(source_path)
            config = SimulationConfig(
                weeks=1,
                sku_count=3,
                demand_source_csv=str(source_path),
                demand_warmup_days=3,
            )

            with self.assertRaisesRegex(ValueError, "requested 10 days"):
                generate_panel(config)

    def test_regime_flags_mark_only_the_configured_category_and_period(self):
        observed, _ = generate_panel(
            SimulationConfig(
                weeks=2,
                sku_count=1600,
                shrink_regime_day=8,
                receiving_regime_day=8,
            )
        )

        day_seven = [row for row in observed if row["date"] == "2024-01-07"]
        day_eight = [row for row in observed if row["date"] == "2024-01-08"]
        self.assertTrue(all(row["receiving_regime_active"] == 0 for row in day_seven))
        self.assertTrue(all(row["receiving_regime_active"] == 1 for row in day_eight))
        hba_rows = [row for row in day_eight if row["category"] == "Health & Beauty"]
        other_rows = [row for row in day_eight if row["category"] != "Health & Beauty"]
        self.assertTrue(hba_rows)
        self.assertTrue(all(row["shrink_regime_active"] == 1 for row in hba_rows))
        self.assertTrue(all(row["shrink_regime_active"] == 0 for row in other_rows))

    def test_rejects_invalid_simulation_size(self):
        with self.assertRaises(ValueError):
            SimulationConfig(weeks=0)
        with self.assertRaises(ValueError):
            SimulationConfig(sku_count=1601)
        with self.assertRaises(ValueError):
            SimulationConfig(mis_scan_probability=1.5)
        with self.assertRaises(ValueError):
            SimulationConfig(return_probability=1.5)
        with self.assertRaises(ValueError):
            SimulationConfig(shrink_regime_multiplier=-1)
        with self.assertRaises(ValueError):
            SimulationConfig(shrink_regime_day=0)

    def test_write_panel_streams_complete_observed_and_truth_files(self):
        config = SimulationConfig(seed=13, weeks=1, sku_count=10)
        expected_observed, expected_truth = generate_panel(config)

        with tempfile.TemporaryDirectory() as temporary_directory:
            observed_path, truth_path = write_panel(config, Path(temporary_directory))
            with observed_path.open(newline="", encoding="utf-8") as file:
                observed_rows = list(csv.DictReader(file))
            with truth_path.open(newline="", encoding="utf-8") as file:
                truth_rows = list(csv.DictReader(file))

        self.assertEqual(len(observed_rows), len(expected_observed))
        self.assertEqual(len(truth_rows), len(expected_truth))
        self.assertEqual(tuple(observed_rows[0]), OBSERVED_COLUMNS)
        self.assertEqual(tuple(truth_rows[0]), TRUTH_COLUMNS)
        self.assertEqual(observed_rows[0]["sku_id"], expected_observed[0]["sku_id"])
        self.assertEqual(truth_rows[0]["sku_id"], expected_truth[0]["sku_id"])


if __name__ == "__main__":
    unittest.main()
