"""CLI entry point for Module 02 empirical statistical analysis."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from perpetual_inventory.simulator import SimulationConfig
from perpetual_inventory.statistical_analysis import (
    run_statistical_suite,
    write_statistical_report,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Module 02 statistical analyses on the simulator panel."
    )
    parser.add_argument("--config", type=Path, default=Path("configs/simulator.json"))
    parser.add_argument("--output", type=Path, default=Path("reports/day2_statistics.md"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--days", type=int, default=730)
    parser.add_argument("--skus", type=int, default=1600)
    parser.add_argument("--test-days", type=int, default=28)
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

    report = run_statistical_suite(config, test_days=args.test_days)
    write_statistical_report(args.output, report)
    print(f"Wrote Module 02 statistical report to {args.output}")


if __name__ == "__main__":
    main()

