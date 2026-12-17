"""CLI entry point for Modules 05-06 value, Pareto, associate, and routing extensions."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from perpetual_inventory.gap_model import analyze_gap_model
from perpetual_inventory.optimization_extensions import (
    run_optimization_extensions,
    write_candidates_csv,
    write_optimization_extensions_report,
)
from perpetual_inventory.simulator import SimulationConfig


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Modules 05-06 value, Pareto, associate, and routing extensions."
    )
    parser.add_argument("--config", type=Path, default=Path("configs/simulator.json"))
    parser.add_argument("--output", type=Path, default=Path("reports/day4_extensions.md"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--days", type=int, default=730)
    parser.add_argument("--skus", type=int, default=1600)
    parser.add_argument("--test-days", type=int, default=28)
    parser.add_argument("--top-k", type=int, default=250)
    args = parser.parse_args()

    with args.config.open(encoding="utf-8") as file:
        settings = json.load(file)
    settings["start_date"] = date.fromisoformat(settings["start_date"])
    if args.seed is not None:
        settings["seed"] = args.seed
    if args.days is not None:
        settings["simulation_days"] = args.days
    if args.skus is not None:
        settings["sku_count"] = args.skus
    config = SimulationConfig(**settings)

    report = run_optimization_extensions(config, test_days=args.test_days, top_k=args.top_k)
    write_optimization_extensions_report(args.output, report)
    model_result = analyze_gap_model(config, test_days=args.test_days, top_k=args.top_k)
    write_candidates_csv(args.output.parent / "day4_candidates.csv", model_result.planning_candidates)
    print(f"Wrote Modules 05-06 extensions report to {args.output}")


if __name__ == "__main__":
    main()
