import csv
import tempfile
import unittest
from pathlib import Path

from perpetual_inventory.simulator import SimulationConfig, generate_panel, write_panel


class SimulatorTests(unittest.TestCase):
    def test_seed_reproduces_both_panels(self):
        config = SimulationConfig(seed=17, weeks=1, sku_count=20)

        first_observed, first_truth = generate_panel(config)
        second_observed, second_truth = generate_panel(config)

        self.assertEqual(first_observed, second_observed)
        self.assertEqual(first_truth, second_truth)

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
        )
        observed, truth = generate_panel(config)

        self.assertTrue(all(row["theft_units"] == 0 for row in truth))
        self.assertTrue(all(row["spoilage_units"] == 0 for row in truth))
        self.assertTrue(all(row["misplaced_stock"] == 0 for row in truth))
        self.assertTrue(all(row["promo_flag"] == 0 for row in observed))
        self.assertTrue(all(row["gap_units_pre_count"] == 0 for row in truth))

    def test_rejects_invalid_simulation_size(self):
        with self.assertRaises(ValueError):
            SimulationConfig(weeks=0)
        with self.assertRaises(ValueError):
            SimulationConfig(sku_count=1601)
        with self.assertRaises(ValueError):
            SimulationConfig(mis_scan_probability=1.5)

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
        self.assertEqual(observed_rows[0]["sku_id"], expected_observed[0]["sku_id"])
        self.assertEqual(truth_rows[0]["sku_id"], expected_truth[0]["sku_id"])


if __name__ == "__main__":
    unittest.main()
