import unittest
from datetime import date, timedelta
from unittest.mock import patch

from perpetual_inventory.gap_model import (
    FEATURE_NAMES,
    _average_precision,
    _evaluate,
    _make_features,
    _SKUHistory,
    analyze_gap_model,
    fit_logistic_regression,
)
from perpetual_inventory.simulator import SimulationConfig


class GapFeatureTests(unittest.TestCase):
    def test_features_use_pre_count_book_and_prior_adjustment_only(self):
        observed = {
            "sku_id": "SKU_0001",
            "category": "Fresh Produce",
            "abc_class": "A",
            "unit_price": 2.5,
            "unit_margin": 0.75,
            "avg_daily_demand_prior": 1.0,
            "promo_flag": 0,
            "weather_index": 0.2,
            "receipt_units_recorded": 0,
            "pos_sales_units": 0,
            "book_on_hand_pre_count": 8,
            "count_minutes": 1.5,
            "cycle_count_event": 1,
            "count_adjustment_units": -100,
            "book_on_hand_end": 0,
        }
        history = _SKUHistory(last_count_day=6, last_count_adjustment=2)

        features = _make_features(observed, history, day_index=10)
        feature_values = dict(zip(FEATURE_NAMES, features))

        self.assertEqual(feature_values["book_on_hand"], 8)
        self.assertEqual(feature_values["last_count_adjustment"], 2)
        self.assertEqual(feature_values["days_since_last_count"], 4)
        self.assertEqual(feature_values["zero_streak"], 1)

        observed["count_adjustment_units"] = 999
        observed["book_on_hand_end"] = 999
        self.assertEqual(features, _make_features(observed, history, day_index=10))


class LogisticRegressionTests(unittest.TestCase):
    def test_fits_simple_binary_pattern(self):
        feature_count = len(FEATURE_NAMES)
        features = []
        labels = []
        zero_streak_index = FEATURE_NAMES.index("zero_streak")
        for label in (0, 1) * 10:
            row = [0.0] * feature_count
            row[zero_streak_index] = float(label)
            features.append(row)
            labels.append(label)

        model = fit_logistic_regression(features, labels)

        self.assertLess(model.predict_probability(features[0]), 0.5)
        self.assertGreater(model.predict_probability(features[1]), 0.5)

    def test_rejects_single_class_training_labels(self):
        features = [[0.0] * len(FEATURE_NAMES)] * 2
        with self.assertRaisesRegex(ValueError, "positive and one negative"):
            fit_logistic_regression(features, [0, 0])


class GapMetricTests(unittest.TestCase):
    def test_average_precision_respects_ranked_positives(self):
        self.assertAlmostEqual(
            _average_precision([1, 0, 1], [0.9, 0.8, 0.1]),
            (1.0 + 2.0 / 3.0) / 2.0,
        )

    def test_evaluation_computes_daily_precision_at_capacity(self):
        rows = [
            {"date": "2024-01-01", "sku_id": "A", "label": 1, "score": 0.9},
            {"date": "2024-01-01", "sku_id": "B", "label": 0, "score": 0.8},
            {"date": "2024-01-01", "sku_id": "C", "label": 1, "score": 0.1},
        ]

        metrics = _evaluate(
            rows, score_name="score", score_is_probability=True, top_k=2
        )

        self.assertEqual(metrics.observations, 3)
        self.assertAlmostEqual(metrics.precision_at_k, 0.5)
        self.assertIsNotNone(metrics.brier_score)
        self.assertIsNotNone(metrics.expected_calibration_error)


class GapModelTimingTests(unittest.TestCase):
    def test_training_uses_previous_day_features_for_next_day_labels(self):
        observed_rows = []
        truth_rows = []
        for day_index in range(7):
            observed_rows.append(
                {
                    "sku_id": "SKU_0001",
                    "date": (date(2024, 1, 1) + timedelta(days=day_index)).isoformat(),
                    "category": "Fresh Produce",
                    "aisle_id": "A01",
                    "abc_class": "A",
                    "unit_price": 2.5,
                    "unit_margin": 0.75,
                    "avg_daily_demand_prior": 1.0,
                    "promo_flag": 0,
                    "weather_index": 0.2,
                    "receipt_units_recorded": 0,
                    "pos_sales_units": day_index,
                    "book_on_hand_pre_count": 8,
                    "count_minutes": 1.5,
                    "cycle_count_event": 1,
                    "count_adjustment_units": 0,
                }
            )
            label = day_index % 2
            truth_rows.append(
                {
                    "material_gap_oracle": label,
                    "gap_label_at_count": label,
                }
            )

        with patch(
            "perpetual_inventory.gap_model.iter_panel",
            return_value=iter(zip(observed_rows, truth_rows)),
        ), patch(
            "perpetual_inventory.gap_model.fit_logistic_regression",
            wraps=fit_logistic_regression,
        ) as fit_model:
            result = analyze_gap_model(
                SimulationConfig(weeks=1, sku_count=1), test_days=2, top_k=1
            )

        self.assertEqual(fit_model.call_args.args[1], [1, 0, 1, 0])
        first_training_row = fit_model.call_args.args[0][0]
        self.assertEqual(
            first_training_row[FEATURE_NAMES.index("pos_sales")], 0.0
        )
        self.assertEqual(result.test_oracle_rows, 2)
        self.assertEqual(result.test_count_label_rows, 2)
        self.assertEqual(result.test_start, "2024-01-06")
        self.assertEqual(result.planning_date, "2024-01-08")
        self.assertEqual(len(result.planning_candidates), 1)
        self.assertEqual(result.planning_candidates[0].days_since_last_count, 1)


if __name__ == "__main__":
    unittest.main()
