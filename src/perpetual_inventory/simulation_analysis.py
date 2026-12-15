"""Censoring diagnostics using simulator-only latent demand and availability."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from perpetual_inventory.simulator import SimulationConfig, iter_panel


@dataclass
class SimulatedSeries:
    category: str
    observed_sales: list[int]
    true_demand: list[int]
    true_sales: list[int]


@dataclass(frozen=True)
class ErrorSummary:
    mae: float
    wape: float
    observations: int


def _error_summary(actual: list[int], predicted: list[float]) -> ErrorSummary:
    error = sum(abs(observed - estimate) for observed, estimate in zip(actual, predicted))
    actual_total = sum(actual)
    return ErrorSummary(
        mae=error / len(actual) if actual else math.nan,
        wape=error / actual_total if actual_total else math.nan,
        observations=len(actual),
    )


def analyze_simulation(
    config: SimulationConfig, *, test_days: int = 28
) -> tuple[dict[str, dict[str, float | int]], dict[str, ErrorSummary | int | float]]:
    if test_days < 1:
        raise ValueError("test_days must be at least 1")
    series_by_sku: dict[str, SimulatedSeries] = {}
    censored_days_by_category: dict[str, int] = defaultdict(int)
    total_days_by_category: dict[str, int] = defaultdict(int)
    material_gap_days_by_category: dict[str, int] = defaultdict(int)

    for observed, truth in iter_panel(config):
        sku_id = observed["sku_id"]
        if sku_id not in series_by_sku:
            series_by_sku[sku_id] = SimulatedSeries(
                category=str(observed["category"]),
                observed_sales=[],
                true_demand=[],
                true_sales=[],
            )
        item = series_by_sku[sku_id]
        item.observed_sales.append(int(observed["pos_sales_units"]))
        item.true_demand.append(int(truth["true_demand_units"]))
        item.true_sales.append(int(truth["true_sales_units"]))
        category = item.category
        censored_days_by_category[category] += int(
            truth["true_sales_units"] < truth["true_demand_units"]
        )
        total_days_by_category[category] += 1
        material_gap_days_by_category[category] += int(
            truth["material_gap_oracle"]
        )

    day_count = config.weeks * 7
    if test_days >= day_count:
        raise ValueError("test_days must be shorter than the simulated history")
    train_days = day_count - test_days

    category_stats: dict[str, dict[str, float | int]] = {}
    category_skus: dict[str, list[SimulatedSeries]] = defaultdict(list)
    for item in series_by_sku.values():
        category_skus[item.category].append(item)

    raw_actual: list[int] = []
    raw_predictions: list[float] = []
    oracle_actual: list[int] = []
    oracle_predictions: list[float] = []

    for category, items in sorted(category_skus.items()):
        demands = [value for item in items for value in item.true_demand]
        observed_sales = [value for item in items for value in item.observed_sales]
        category_stats[category] = {
            "sku_count": len(items),
            "observations": len(demands),
            "mean_true_demand": statistics.fmean(demands),
            "observed_zero_fraction": sum(value == 0 for value in observed_sales)
            / len(observed_sales),
            "censoring_fraction": censored_days_by_category[category]
            / total_days_by_category[category],
            "material_gap_fraction": material_gap_days_by_category[category]
            / total_days_by_category[category],
        }

        for item in items:
            train_observed = item.observed_sales[:train_days]
            train_uncensored = [
                demand
                for demand, sales in zip(
                    item.true_demand[:train_days], item.true_sales[:train_days]
                )
                if demand == sales
            ]
            if not train_observed or not train_uncensored:
                continue
            test_demand = item.true_demand[train_days:]
            raw_actual.extend(test_demand)
            raw_predictions.extend([statistics.fmean(train_observed)] * len(test_demand))
            oracle_actual.extend(test_demand)
            oracle_predictions.extend(
                [statistics.fmean(train_uncensored)] * len(test_demand)
            )

    summary: dict[str, ErrorSummary | int | float] = {
        "raw_sales_training": _error_summary(raw_actual, raw_predictions),
        "uncensored_only_oracle": _error_summary(oracle_actual, oracle_predictions),
        "skus": len(series_by_sku),
        "train_days": train_days,
        "test_days": test_days,
        "censoring_fraction": sum(censored_days_by_category.values())
        / sum(total_days_by_category.values()),
        "material_gap_fraction": sum(material_gap_days_by_category.values())
        / sum(total_days_by_category.values()),
    }
    return category_stats, summary


def write_simulation_report(
    path: Path,
    category_stats: dict[str, dict[str, float | int]],
    summary: dict[str, ErrorSummary | int | float],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        file.write("# Simulator demand-censoring diagnostic\n\n")
        file.write(
            "This is a controlled synthetic experiment. It is not M5 evidence or "
            "a real-store demand estimate. The simulator constructs true demand and "
            "availability, so its uncensored flag is an oracle unavailable in M5.\n\n"
        )
        file.write(
            "| Category | SKUs | Days | Mean true demand | Observed zero fraction "
            "| Censored fraction | Material-gap fraction |\n"
            "|---|---:|---:|---:|---:|---:|---:|\n"
        )
        for category, values in sorted(category_stats.items()):
            file.write(
                f"| {category} | {values['sku_count']} | {values['observations']} "
                f"| {values['mean_true_demand']:.4f} "
                f"| {values['observed_zero_fraction']:.4f} "
                f"| {values['censoring_fraction']:.4f} "
                f"| {values['material_gap_fraction']:.4f} |\n"
            )
        file.write(
            f"\nOverall censoring fraction: {summary['censoring_fraction']:.4f}; "
            f"overall material-gap fraction: {summary['material_gap_fraction']:.4f}.\n"
        )

        file.write(
            "\n## Rolling holdout (constant-mean diagnostic)\n\n"
            f"Train days: {summary['train_days']}; test days: {summary['test_days']}; "
            f"SKUs: {summary['skus']}; overall censored fraction: "
            f"{summary['censoring_fraction']:.4f}.\n\n"
            "| Training target | MAE on true test demand | WAPE on true test demand "
            "| Test points |\n|---|---:|---:|---:|\n"
        )
        for name, label in (
            ("raw_sales_training", "All observed POS sales"),
            ("uncensored_only_oracle", "Only truly uncensored training days (oracle)"),
        ):
            metric = summary[name]
            assert isinstance(metric, ErrorSummary)
            file.write(
                f"| {label} | {metric.mae:.4f} | {metric.wape:.4f} "
                f"| {metric.observations} |\n"
            )
        file.write(
            "\nThe second row is an oracle-mask comparison, not a deployable method: "
            "it uses simulator-only knowledge of whether demand was censored. It "
            "shows the direction and possible size of censoring bias under this "
            "simulator only. M5 has no such availability mask. The constant-mean "
            "forecast is a diagnostic, not the required gradient-boosting baseline.\n"
        )
