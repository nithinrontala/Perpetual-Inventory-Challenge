"""EDA and rolling-origin baselines for a long-form daily sales panel."""

from __future__ import annotations

import csv
import math
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path


@dataclass
class SeriesData:
    category: str
    dates: list[str] = field(default_factory=list)
    sales: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class ForecastMetrics:
    mae: float
    wape: float
    mase: float
    observations: int
    actual_units: int


def _metrics(actual: list[int], predicted: list[float], scale: float) -> ForecastMetrics:
    absolute_errors = [abs(y - p) for y, p in zip(actual, predicted)]
    denominator = sum(actual)
    return ForecastMetrics(
        mae=statistics.fmean(absolute_errors) if absolute_errors else 0.0,
        wape=sum(absolute_errors) / denominator if denominator else math.nan,
        mase=(statistics.fmean(absolute_errors) / scale) if scale > 0 else math.nan,
        observations=len(actual),
        actual_units=denominator,
    )


def _quantile(values: list[int], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(ordered[lower])
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def _pinball(actual: int, forecast: float, quantile: float) -> float:
    error = actual - forecast
    return max(quantile * error, (quantile - 1) * error)


def analyze_panel(
    path: Path,
    *,
    test_days: int = 28,
    seasonal_period: int = 7,
) -> tuple[dict[str, dict[str, float | int]], dict[str, ForecastMetrics | float | int]]:
    """Return category demand statistics and leakage-safe one-step baseline metrics."""
    if test_days < 1 or seasonal_period < 1:
        raise ValueError("test_days and seasonal_period must be positive")

    series_by_sku: dict[str, SeriesData] = {}
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        required = {"sku_id", "category", "date", "sales_units"}
        missing = required.difference(reader.fieldnames or ())
        if missing:
            raise ValueError(f"demand panel is missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            sku_id = row["sku_id"]
            values = series_by_sku.setdefault(sku_id, SeriesData(category=row["category"]))
            if values.category != row["category"]:
                raise ValueError(f"SKU {sku_id} has multiple categories")
            values.dates.append(row["date"])
            try:
                sales_units = int(row["sales_units"])
            except ValueError as error:
                raise ValueError(f"invalid sales_units for SKU {sku_id}") from error
            if sales_units < 0:
                raise ValueError(f"negative sales_units for SKU {sku_id}")
            values.sales.append(sales_units)

    if not series_by_sku:
        raise ValueError("demand panel contains no rows")

    by_category: dict[str, list[SeriesData]] = defaultdict(list)
    for values in series_by_sku.values():
        if len(values.sales) <= test_days + seasonal_period:
            raise ValueError(
                f"SKU series needs more than {test_days + seasonal_period} days"
            )
        if values.dates != sorted(values.dates):
            raise ValueError("daily panel must be sorted by date within each SKU")
        parsed_dates = [date.fromisoformat(value) for value in values.dates]
        if any(
            current - previous != timedelta(days=1)
            for previous, current in zip(parsed_dates, parsed_dates[1:])
        ):
            raise ValueError("daily panel must contain contiguous dates within each SKU")
        by_category[values.category].append(values)

    category_stats: dict[str, dict[str, float | int]] = {}
    metrics_by_model: dict[str, list[ForecastMetrics]] = defaultdict(list)
    pinball_sums = {"q50": 0.0, "q90": 0.0}
    pinball_count = 0

    for category, category_series in sorted(by_category.items()):
        all_sales = [sales for item in category_series for sales in item.sales]
        total_days = len(all_sales)
        zero_days = sum(value == 0 for value in all_sales)
        positive_values = [value for value in all_sales if value > 0]
        quadrants = {
            "smooth": 0,
            "erratic": 0,
            "intermittent": 0,
            "lumpy": 0,
            "zero_only": 0,
        }
        for item in category_series:
            nonzero = [value for value in item.sales if value > 0]
            if not nonzero:
                quadrants["zero_only"] += 1
                continue
            adi = len(item.sales) / len(nonzero)
            cv_squared = (
                statistics.pvariance(nonzero) / (statistics.fmean(nonzero) ** 2)
            )
            if adi < 1.32:
                quadrant = "smooth" if cv_squared < 0.49 else "erratic"
            else:
                quadrant = "intermittent" if cv_squared < 0.49 else "lumpy"
            quadrants[quadrant] += 1
        category_stats[category] = {
            "sku_count": len(category_series),
            "observations": total_days,
            "mean_sales": statistics.fmean(all_sales),
            "zero_fraction": zero_days / total_days,
            "adi_cv2_quadrants": quadrants,
            "mean_positive_sales": (
                statistics.fmean(positive_values) if positive_values else 0.0
            ),
        }

        for item in category_series:
            values = item.sales
            train_end = len(values) - test_days
            train = values[:train_end]
            seasonal_scale = statistics.fmean(
                abs(train[index] - train[index - seasonal_period])
                for index in range(seasonal_period, len(train))
            )
            actual: list[int] = []
            seasonal_predictions: list[float] = []
            trailing_mean_predictions: list[float] = []

            for index in range(train_end, len(values)):
                history = values[:index]
                actual.append(values[index])
                seasonal_predictions.append(float(values[index - seasonal_period]))
                trailing = history[-28:]
                trailing_mean_predictions.append(statistics.fmean(trailing))
                median_forecast = _quantile(trailing, 0.50)
                upper_forecast = _quantile(trailing, 0.90)
                pinball_sums["q50"] += _pinball(values[index], median_forecast, 0.50)
                pinball_sums["q90"] += _pinball(values[index], upper_forecast, 0.90)
                pinball_count += 1

            metrics_by_model["seasonal_naive_7"].append(
                _metrics(actual, seasonal_predictions, seasonal_scale)
            )
            metrics_by_model["trailing_mean_28"].append(
                _metrics(actual, trailing_mean_predictions, seasonal_scale)
            )

    aggregated: dict[str, ForecastMetrics | float | int] = {}
    for name, per_series in sorted(metrics_by_model.items()):
        total_observations = sum(metric.observations for metric in per_series)
        total_actual_units = sum(metric.actual_units for metric in per_series)
        finite_mase = [
            metric.mase for metric in per_series if math.isfinite(metric.mase)
        ]
        aggregated[name] = ForecastMetrics(
            mae=sum(metric.mae * metric.observations for metric in per_series)
            / total_observations,
            wape=sum(
                metric.wape * metric.actual_units
                for metric in per_series
                if math.isfinite(metric.wape)
            )
            / total_actual_units
            if total_actual_units
            else math.nan,
            mase=statistics.fmean(finite_mase) if finite_mase else math.nan,
            observations=total_observations,
            actual_units=total_actual_units,
        )
    aggregated["pinball_q50"] = pinball_sums["q50"] / pinball_count
    aggregated["pinball_q90"] = pinball_sums["q90"] / pinball_count
    aggregated["forecast_observations"] = pinball_count
    aggregated["series_count"] = len(series_by_sku)
    aggregated["test_days_per_series"] = test_days
    return category_stats, aggregated


def write_analysis_report(
    path: Path,
    category_stats: dict[str, dict[str, float | int]],
    forecast_metrics: dict[str, ForecastMetrics | float | int],
    *,
    source_description: str,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        file.write("# Demand EDA and forecasting baseline\n\n")
        file.write(f"Data source: {source_description}.\n\n")
        file.write(
            "This analysis forecasts observed daily sales. M5 does not include "
            "on-hand or shelf-availability labels, so these results do not identify "
            "uncensored demand or quantify sales censoring.\n\n"
        )
        file.write(
            "## Demand summary\n\n"
            "| Category | SKUs | Rows | Mean units/day | Zero-sales fraction | "
            "Mean positive units |\n|---|---:|---:|---:|---:|---:|\n"
        )
        for category, values in sorted(category_stats.items()):
            file.write(
                f"| {category} | {values['sku_count']} | {values['observations']} "
                f"| {values['mean_sales']:.4f} | {values['zero_fraction']:.4f} "
                f"| {values['mean_positive_sales']:.4f} |\n"
            )
        file.write("\n### ADI/CV² SKU counts\n\n")
        file.write(
            "| Category | Smooth | Erratic | Intermittent | Lumpy | All-zero |\n"
            "|---|---:|---:|---:|---:|---:|\n"
        )
        for category, values in sorted(category_stats.items()):
            quadrants = values["adi_cv2_quadrants"]
            file.write(
                f"| {category} | {quadrants['smooth']} | {quadrants['erratic']} "
                f"| {quadrants['intermittent']} | {quadrants['lumpy']} "
                f"| {quadrants['zero_only']} |\n"
            )

        file.write("\n## Rolling-origin one-step forecasts\n\n")
        file.write(
            "Each SKU uses its final test window. A prediction for day `t` uses only "
            "that SKU's observations before `t`; test observations become available "
            "for later rolling one-step predictions. WAPE is pooled by volume; MASE "
            "is averaged by series. Both methods forecast observed sales, not latent "
            "demand.\n\n"
        )
        file.write(
            "| Method / metric | MAE | WAPE | MASE | Test observations |\n"
            "|---|---:|---:|---:|---:|\n"
        )
        for name in ("seasonal_naive_7", "trailing_mean_28"):
            metric = forecast_metrics[name]
            assert isinstance(metric, ForecastMetrics)
            file.write(
                f"| {name} | {metric.mae:.4f} | {metric.wape:.4f} "
                f"| {metric.mase:.4f} | {metric.observations} |\n"
            )
        file.write(
            f"\nEmpirical rolling-window pinball loss: q50="
            f"{forecast_metrics['pinball_q50']:.4f}, q90="
            f"{forecast_metrics['pinball_q90']:.4f} "
            f"(n={forecast_metrics['forecast_observations']}).\n"
        )
        file.write(
            "\n## Interpretation and limits\n\n"
            "- MAPE is not reported: it is undefined for zero actual sales and "
            "unstable for intermittent low-volume series.\n"
            "- The M5 panel has no availability indicator. A censoring-aware demand "
            "model cannot be identified from these fields alone; use the simulator "
            "for a clearly labeled oracle-mask experiment or obtain availability "
            "signals before claiming a deployable correction.\n"
            "- These simple baselines are an initial benchmark, not the required "
            "strong gradient-boosting baseline. Compare a lag/rolling/calendar/price "
            "LightGBM model next, using the same chronological folds and covariates.\n"
        )
