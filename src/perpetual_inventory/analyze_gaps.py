"""Command-line entry point for the Day 3 gap-risk baseline."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from perpetual_inventory.gap_model import analyze_gap_model, write_gap_report
from perpetual_inventory.simulator import SimulationConfig


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate gap-risk baselines on seeded simulator truth."
    )
    parser.add_argument("--config", type=Path, default=Path("configs/simulator.json"))
    parser.add_argument("--output", type=Path, default=Path("reports/day3_gap_model.md"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--weeks", type=int)
    parser.add_argument("--days", type=int)
    parser.add_argument("--skus", type=int)
    parser.add_argument("--demand-source-csv", type=Path)
    parser.add_argument("--demand-source-store")
    parser.add_argument("--demand-warmup-days", type=int)
    parser.add_argument("--test-days", type=int, default=28)
    parser.add_argument("--top-k", type=int, default=250)
    args = parser.parse_args()

    with args.config.open(encoding="utf-8") as file:
        settings = json.load(file)
    settings["start_date"] = date.fromisoformat(settings["start_date"])
    if args.seed is not None:
        settings["seed"] = args.seed
    if args.weeks is not None:
        settings["weeks"] = args.weeks
    if args.days is not None:
        settings["simulation_days"] = args.days
    if args.skus is not None:
        settings["sku_count"] = args.skus
    if args.demand_source_csv is not None:
        settings["demand_source_csv"] = str(args.demand_source_csv)
    if args.demand_source_store is not None:
        settings["demand_source_store"] = args.demand_source_store
    if args.demand_warmup_days is not None:
        settings["demand_warmup_days"] = args.demand_warmup_days
    config = SimulationConfig(**settings)

    result = analyze_gap_model(
        config, test_days=args.test_days, top_k=args.top_k
    )
    write_gap_report(args.output, result)
    print(f"Wrote simulator-only gap-risk report to {args.output}")
    print(
        f"Training labels={result.training_count_labels}, "
        f"positive={result.training_positive_labels}, "
        f"test_oracle_rows={result.test_oracle_rows}, "
        f"test_count_labels={result.test_count_label_rows}, "
        f"test_days={result.test_days}, k={result.top_k}"
    )
    print(f"Demand input={result.demand_source}")


if __name__ == "__main__":
    main()
