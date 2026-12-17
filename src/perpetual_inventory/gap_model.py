"""Leakage-conscious gap-risk baselines on the seeded inventory simulator."""

from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Sequence

from perpetual_inventory.simulator import CATEGORIES, SimulationConfig, iter_panel


_ABC_CLASSES = ("A", "B", "C")
_CATEGORY_NAMES = tuple(category.name for category in CATEGORIES)
_NUMERIC_FEATURES = (
    "unit_price",
    "unit_margin",
    "demand_prior",
    "promo_flag",
    "weather_index",
    "receipt_units",
    "pos_sales",
    "book_on_hand",
    "count_minutes",
    "sales_mean_7",
    "sales_mean_28",
    "zero_streak",
    "zero_streak_over_demand",
    "book_days_supply",
    "days_since_last_count",
    "last_count_adjustment",
    "last_abs_count_adjustment",
)
FEATURE_NAMES = (
    *_NUMERIC_FEATURES,
    *(f"category={category}" for category in _CATEGORY_NAMES),
    *(f"abc_class={abc_class}" for abc_class in _ABC_CLASSES),
)


@dataclass
class _SKUHistory:
    recent_sales: deque[int] = field(default_factory=lambda: deque(maxlen=28))
    zero_streak: int = 0
    last_count_day: int | None = None
    last_count_adjustment: int = 0


@dataclass(frozen=True)
class EvaluationMetrics:
    observations: int
    positives: int
    prevalence: float
    average_precision: float
    precision_at_k: float | None
    brier_score: float | None
    expected_calibration_error: float | None


@dataclass(frozen=True)
class RiskCandidate:
    sku_id: str
    category: str
    aisle_id: str
    abc_class: str
    count_minutes: float
    demand_prior: float
    unit_margin: float
    gap_probability: float
    days_since_last_count: int


@dataclass(frozen=True)
class GapModelResult:
    seed: int
    sku_count: int
    demand_source: str
    train_days: int
    test_days: int
    test_start: str
    training_count_labels: int
    training_positive_labels: int
    test_oracle_rows: int
    test_count_label_rows: int
    top_k: int
    planning_date: str
    planning_candidates: tuple[RiskCandidate, ...]
    oracle_metrics: dict[str, EvaluationMetrics]
    count_metrics: dict[str, EvaluationMetrics]
    category_metrics: dict[str, EvaluationMetrics]


@dataclass(frozen=True)
class LogisticModel:
    means: tuple[float, ...]
    scales: tuple[float, ...]
    coefficients: tuple[float, ...]
    intercept: float

    def predict_probability(self, features: Sequence[float]) -> float:
        if len(features) != len(self.means):
            raise ValueError(f"expected {len(self.means)} features")
        standardized = (
            (value - mean) / scale
            for value, mean, scale in zip(features, self.means, self.scales)
        )
        score = self.intercept + sum(
            coefficient * value
            for coefficient, value in zip(self.coefficients, standardized)
        )
        return _sigmoid(score)


def _sigmoid(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exponential = math.exp(value)
    return exponential / (1.0 + exponential)


def fit_logistic_regression(
    features: Sequence[Sequence[float]],
    labels: Sequence[int],
    *,
    iterations: int = 160,
    learning_rate: float = 0.1,
    l2_penalty: float = 0.1,
) -> LogisticModel:
    """Fit a small standardized logistic model using batch gradient descent."""
    if not features or len(features) != len(labels):
        raise ValueError("features and labels must have the same non-zero row count")
    if iterations < 1 or learning_rate <= 0 or l2_penalty < 0:
        raise ValueError("iterations and learning_rate must be positive; L2 non-negative")
    if any(label not in (0, 1) for label in labels):
        raise ValueError("logistic regression labels must be binary")
    if len({len(row) for row in features}) != 1:
        raise ValueError("all feature rows must have the same number of columns")
    if len(features[0]) != len(FEATURE_NAMES):
        raise ValueError(f"expected {len(FEATURE_NAMES)} features")
    if len(set(labels)) != 2:
        raise ValueError("training requires at least one positive and one negative label")

    means = tuple(
        statistics.fmean(row[column] for row in features)
        for column in range(len(FEATURE_NAMES))
    )
    scales = tuple(
        math.sqrt(statistics.pvariance(row[column] for row in features)) or 1.0
        for column in range(len(FEATURE_NAMES))
    )
    standardized = [
        tuple((value - mean) / scale for value, mean, scale in zip(row, means, scales))
        for row in features
    ]

    positive_fraction = sum(labels) / len(labels)
    intercept = math.log(positive_fraction / (1.0 - positive_fraction))
    coefficients = [0.0] * len(FEATURE_NAMES)

    for _ in range(iterations):
        intercept_gradient = 0.0
        coefficient_gradients = [0.0] * len(FEATURE_NAMES)
        for row, label in zip(standardized, labels):
            probability = _sigmoid(
                intercept
                + sum(coefficient * value for coefficient, value in zip(coefficients, row))
            )
            error = probability - label
            intercept_gradient += error
            for index, value in enumerate(row):
                coefficient_gradients[index] += error * value

        row_count = len(labels)
        intercept -= learning_rate * intercept_gradient / row_count
        for index, gradient in enumerate(coefficient_gradients):
            gradient = gradient / row_count + l2_penalty * coefficients[index]
            coefficients[index] -= learning_rate * gradient

    return LogisticModel(means, scales, tuple(coefficients), intercept)


def _make_features(
    observed: dict[str, object], history: _SKUHistory, day_index: int
) -> tuple[float, ...]:
    demand = float(observed["avg_daily_demand_prior"])
    sales_today = int(observed["pos_sales_units"])
    book_on_hand = int(observed["book_on_hand_pre_count"])
    recent_sales = [*history.recent_sales, sales_today]
    zero_streak = history.zero_streak + 1 if sales_today == 0 else 0
    days_since_count = (
        day_index + 1
        if history.last_count_day is None
        else day_index - history.last_count_day
    )
    numeric = (
        float(observed["unit_price"]),
        float(observed["unit_margin"]),
        demand,
        float(observed["promo_flag"]),
        float(observed["weather_index"]),
        float(observed["receipt_units_recorded"]),
        float(sales_today),
        float(book_on_hand),
        float(observed["count_minutes"]),
        statistics.fmean(recent_sales[-7:]),
        statistics.fmean(recent_sales[-28:]),
        float(zero_streak),
        zero_streak / max(demand, 0.1),
        book_on_hand / max(demand, 0.1),
        float(days_since_count),
        float(history.last_count_adjustment),
        float(abs(history.last_count_adjustment)),
    )
    category = str(observed["category"])
    abc_class = str(observed["abc_class"])
    if category not in _CATEGORY_NAMES or abc_class not in _ABC_CLASSES:
        raise ValueError(f"unknown category or ABC class for SKU {observed['sku_id']}")
    return (
        *numeric,
        *(float(category == name) for name in _CATEGORY_NAMES),
        *(float(abc_class == name) for name in _ABC_CLASSES),
    )


def _average_precision(labels: Sequence[int], scores: Sequence[float]) -> float:
    positives = sum(labels)
    if not positives:
        return math.nan
    ranked = sorted(range(len(labels)), key=lambda index: (-scores[index], index))
    found = 0
    precision_sum = 0.0
    for rank, index in enumerate(ranked, start=1):
        if labels[index]:
            found += 1
            precision_sum += found / rank
    return precision_sum / positives


def _precision_at_k(
    rows: Sequence[dict[str, object]], score_name: str, top_k: int
) -> float:
    by_date: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        by_date[str(row["date"])].append(row)

    selected_count = 0
    found_count = 0
    for daily_rows in by_date.values():
        selected = sorted(
            daily_rows,
            key=lambda row: (-float(row[score_name]), str(row["sku_id"])),
        )[: min(top_k, len(daily_rows))]
        selected_count += len(selected)
        found_count += sum(int(row["label"]) for row in selected)
    return found_count / selected_count if selected_count else math.nan


def _calibration_metrics(
    labels: Sequence[int], probabilities: Sequence[float]
) -> tuple[float, float]:
    brier = statistics.fmean(
        (probability - label) ** 2 for label, probability in zip(labels, probabilities)
    )
    bin_count = 10
    bin_rows: list[list[tuple[int, float]]] = [[] for _ in range(bin_count)]
    for label, probability in zip(labels, probabilities):
        bin_index = min(int(probability * bin_count), bin_count - 1)
        bin_rows[bin_index].append((label, probability))
    calibration_error = sum(
        len(rows)
        / len(labels)
        * abs(
            statistics.fmean(label for label, _ in rows)
            - statistics.fmean(probability for _, probability in rows)
        )
        for rows in bin_rows
        if rows
    )
    return brier, calibration_error


def _evaluate(
    rows: Sequence[dict[str, object]],
    *,
    score_name: str,
    score_is_probability: bool,
    top_k: int | None,
) -> EvaluationMetrics:
    if not rows:
        raise ValueError("cannot evaluate an empty dataset")
    labels = [int(row["label"]) for row in rows]
    scores = [float(row[score_name]) for row in rows]
    positives = sum(labels)
    brier: float | None = None
    calibration_error: float | None = None
    if score_is_probability:
        brier, calibration_error = _calibration_metrics(labels, scores)
    return EvaluationMetrics(
        observations=len(rows),
        positives=positives,
        prevalence=positives / len(rows),
        average_precision=_average_precision(labels, scores),
        precision_at_k=(
            _precision_at_k(rows, score_name, top_k) if top_k is not None else None
        ),
        brier_score=brier,
        expected_calibration_error=calibration_error,
    )


def _format_metric(value: float | None) -> str:
    if value is None or math.isnan(value):
        return "n/a"
    return f"{value:.4f}"


def analyze_gap_model(
    config: SimulationConfig,
    *,
    test_days: int = 28,
    top_k: int = 250,
) -> GapModelResult:
    """Train on earlier count labels, then score later oracle and count labels."""
    day_count = config.day_count
    if not 1 <= test_days < day_count:
        raise ValueError("test_days must be positive and shorter than the simulation")
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    train_days = day_count - test_days
    histories: dict[str, _SKUHistory] = {}
    previous_features: dict[str, tuple[float, ...]] = {}
    training_features: list[tuple[float, ...]] = []
    training_labels: list[int] = []
    test_rows: list[dict[str, object]] = []
    test_features: list[tuple[float, ...]] = []
    test_dates: set[str] = set()
    latest_observed_by_sku: dict[str, dict[str, object]] = {}
    rng = random.Random(config.seed)

    for observed, truth in iter_panel(config):
        sku_id = str(observed["sku_id"])
        day = date.fromisoformat(str(observed["date"]))
        day_index = (day - config.start_date).days
        history = histories.setdefault(sku_id, _SKUHistory())
        features = _make_features(observed, history, day_index)
        latest_observed_by_sku[sku_id] = observed

        if day_index > 0:
            prior_day_features = previous_features[sku_id]
            if day_index < train_days:
                if truth["gap_label_at_count"] is not None:
                    training_features.append(prior_day_features)
                    training_labels.append(int(truth["gap_label_at_count"]))
            else:
                prior_feature_values = dict(zip(FEATURE_NAMES, prior_day_features))
                prior_category = next(
                    category
                    for category in _CATEGORY_NAMES
                    if prior_feature_values[f"category={category}"] == 1.0
                )
                prior_abc_class = next(
                    abc_class
                    for abc_class in _ABC_CLASSES
                    if prior_feature_values[f"abc_class={abc_class}"] == 1.0
                )
                test_dates.add(str(observed["date"]))
                test_rows.append(
                    {
                        "date": str(observed["date"]),
                        "sku_id": sku_id,
                        "category": prior_category,
                        "abc_class": prior_abc_class,
                        "oracle_label": int(truth["material_gap_oracle"]),
                        "count_label": (
                            None
                            if truth["gap_label_at_count"] is None
                            else int(truth["gap_label_at_count"])
                        ),
                        "random_score": rng.random(),
                        "abc_score": float(
                            {"A": 3, "B": 2, "C": 1}[prior_abc_class]
                        ),
                        "high_activity_score": prior_feature_values["sales_mean_28"],
                        "low_stock_score": -prior_feature_values["book_days_supply"],
                        "zero_streak_score": prior_feature_values[
                            "zero_streak_over_demand"
                        ],
                    }
                )
                test_features.append(prior_day_features)

        previous_features[sku_id] = features

        history.recent_sales.append(int(observed["pos_sales_units"]))
        history.zero_streak = (
            history.zero_streak + 1
            if int(observed["pos_sales_units"]) == 0
            else 0
        )
        if observed["cycle_count_event"]:
            history.last_count_day = day_index
            history.last_count_adjustment = int(observed["count_adjustment_units"])

    if not training_features:
        raise ValueError("simulation produced no count-observed training labels")
    model = fit_logistic_regression(training_features, training_labels)
    for row, features in zip(test_rows, test_features):
        row["logistic_probability"] = model.predict_probability(features)
    last_day_index = day_count - 1
    planning_candidates = []
    for sku_id in sorted(latest_observed_by_sku):
        observed = latest_observed_by_sku[sku_id]
        feature_values = dict(zip(FEATURE_NAMES, previous_features[sku_id]))
        category = next(
            name
            for name in _CATEGORY_NAMES
            if feature_values[f"category={name}"] == 1.0
        )
        abc_class = next(
            name
            for name in _ABC_CLASSES
            if feature_values[f"abc_class={name}"] == 1.0
        )
        last_count_day = histories[sku_id].last_count_day
        days_since_last_count = (
            last_day_index + 1
            if last_count_day is None
            else last_day_index + 1 - last_count_day
        )
        planning_candidates.append(
            RiskCandidate(
                sku_id=sku_id,
                category=category,
                aisle_id=str(observed["aisle_id"]),
                abc_class=abc_class,
                count_minutes=feature_values["count_minutes"],
                demand_prior=feature_values["demand_prior"],
                unit_margin=feature_values["unit_margin"],
                gap_probability=model.predict_probability(previous_features[sku_id]),
                days_since_last_count=days_since_last_count,
            )
        )

    model_names = (
        "Random",
        "ABC priority",
        "High recent sales",
        "Low book stock",
        "Zero streak / demand",
        "Logistic regression",
    )
    score_names = {
        "Random": "random_score",
        "ABC priority": "abc_score",
        "High recent sales": "high_activity_score",
        "Low book stock": "low_stock_score",
        "Zero streak / demand": "zero_streak_score",
        "Logistic regression": "logistic_probability",
    }

    oracle_rows = [
        {**row, "label": int(row["oracle_label"])} for row in test_rows
    ]
    count_rows = [
        {**row, "label": int(row["count_label"])}
        for row in test_rows
        if row["count_label"] is not None
    ]
    if not count_rows:
        raise ValueError("test window contains no count-observed labels")

    oracle_metrics = {
        name: _evaluate(
            oracle_rows,
            score_name=score_names[name],
            score_is_probability=name == "Logistic regression",
            top_k=top_k,
        )
        for name in model_names
    }
    count_metrics = {
        name: _evaluate(
            count_rows,
            score_name=score_names[name],
            score_is_probability=name == "Logistic regression",
            top_k=None,
        )
        for name in model_names
    }
    category_metrics: dict[str, EvaluationMetrics] = {}
    for category in _CATEGORY_NAMES:
        category_rows = [
            row for row in oracle_rows if row["category"] == category
        ]
        if category_rows:
            category_metrics[category] = _evaluate(
                category_rows,
                score_name="logistic_probability",
                score_is_probability=True,
                top_k=None,
            )

    return GapModelResult(
        seed=config.seed,
        sku_count=config.sku_count,
        demand_source=(
            "m5_observed_sales_proxy"
            if config.demand_source_csv is not None
            else "synthetic_poisson"
        ),
        train_days=train_days,
        test_days=test_days,
        test_start=min(test_dates),
        training_count_labels=len(training_labels),
        training_positive_labels=sum(training_labels),
        test_oracle_rows=len(oracle_rows),
        test_count_label_rows=len(count_rows),
        top_k=min(top_k, config.sku_count),
        planning_date=(config.start_date + timedelta(days=day_count)).isoformat(),
        planning_candidates=tuple(planning_candidates),
        oracle_metrics=oracle_metrics,
        count_metrics=count_metrics,
        category_metrics=category_metrics,
    )


def write_gap_report(path: Path, result: GapModelResult) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        file.write("# Day 3: simulated inventory-gap risk baseline\n\n")
        file.write(
            "This is a deterministic simulator experiment, not evidence of "
            "real-store performance. M5 contains sales but no inventory-gap labels; "
            "all gap labels and evaluation truth are generated by the simulator.\n\n"
        )
        file.write(
            f"- Seed: {result.seed}; SKUs: {result.sku_count}; "
            f"demand input: `{result.demand_source}`; "
            f"training period: {result.train_days} days; "
            f"test period: {result.test_days} days from {result.test_start}.\n"
            f"- Training uses {result.training_count_labels:,} labels observed at "
            f"simulated counts only ({result.training_positive_labels:,} positive).\n"
            f"- Test includes {result.test_oracle_rows:,} oracle-labeled SKU-days "
            f"and {result.test_count_label_rows:,} count-observed labels.\n"
            f"- Daily capacity metric: precision@{result.top_k} on oracle test rows.\n\n"
        )
        if result.demand_source == "m5_observed_sales_proxy":
            file.write(
                "The M5 input is recorded sales used as a demand-path proxy, not "
                "verified uncensored demand. The simulator generates all gap labels "
                "and evaluation truth for this run.\n\n"
            )
        file.write("## Held-out simulator-oracle comparison\n\n")
        file.write(
            "Every test SKU-day is scored against simulator truth. This is an "
            "oracle evaluation that would not be available in a retailer. "
            "Average precision is reported as the PR-AUC-style ranking metric; "
            "the random baseline's expected precision is the test prevalence.\n\n"
        )
        file.write(
            "| Method | Rows | Gap prevalence | Average precision | Precision@k "
            "| Brier | 10-bin ECE |\n"
            "|---|---:|---:|---:|---:|---:|---:|\n"
        )
        for name, metrics in result.oracle_metrics.items():
            file.write(
                f"| {name} | {metrics.observations:,} | {metrics.prevalence:.4f} "
                f"| {_format_metric(metrics.average_precision)} "
                f"| {_format_metric(metrics.precision_at_k)} "
                f"| {_format_metric(metrics.brier_score)} "
                f"| {_format_metric(metrics.expected_calibration_error)} |\n"
            )

        file.write("\n## Held-out count-observed labels\n\n")
        file.write(
            "This cohort is selected by the simulator's legacy ABC count schedule "
            "and is therefore missing-not-at-random. Its metrics are not a "
            "representative estimate of all SKU-days; precision@k is omitted "
            "because only a small subset is counted on any date.\n\n"
        )
        file.write(
            "| Method | Counted rows | Positive labels | Prevalence | Average precision "
            "| Brier | 10-bin ECE |\n"
            "|---|---:|---:|---:|---:|---:|---:|\n"
        )
        for name, metrics in result.count_metrics.items():
            file.write(
                f"| {name} | {metrics.observations:,} | {metrics.positives:,} "
                f"| {metrics.prevalence:.4f} "
                f"| {_format_metric(metrics.average_precision)} "
                f"| {_format_metric(metrics.brier_score)} "
                f"| {_format_metric(metrics.expected_calibration_error)} |\n"
            )

        file.write("\n## Oracle results by category\n\n")
        file.write(
            "| Category | SKU-days | Gap prevalence | Logistic average precision "
            "| Brier | 10-bin ECE |\n|---|---:|---:|---:|---:|---:|\n"
        )
        for category, metrics in result.category_metrics.items():
            file.write(
                f"| {category} | {metrics.observations:,} | {metrics.prevalence:.4f} "
                f"| {_format_metric(metrics.average_precision)} "
                f"| {_format_metric(metrics.brier_score)} "
                f"| {_format_metric(metrics.expected_calibration_error)} |\n"
            )

        file.write(
            "\n## Interpretation and boundaries\n\n"
            "- This baseline predicts the next day's pre-count material-gap "
            "label from the preceding day's close. Features use only that "
            "preceding observable row and earlier history: pre-count book "
            "balance, POS sales, receipts, metadata, trailing sales, zero "
            "streak, and the previous count's adjustment. The target day's "
            "observations, count adjustment, post-count book balance, and all "
            "truth columns are excluded from predictors.\n"
            "- Logistic regression is trained on count-observed labels only, then "
            "tested separately on selected count labels and the full oracle "
            "population. Count-label results inherit ABC selection bias.\n"
            "- Brier score and calibration error are diagnostics, not proof of "
            "production calibration. The logistic probabilities are not calibrated "
            "on a representative real-world sample.\n"
            "- This Day 3 baseline does not implement LightGBM, DLinear, TFT, "
            "signed-gap regression, a causal evaluation, or a deployable "
            "censor-aware demand model. M5 cannot supply the missing availability "
            "or gap labels.\n"
        )
