"""CLI entry point for Module 04 gap prediction model ladder."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from perpetual_inventory.model_ladder import run_model_ladder, write_model_ladder_report
from perpetual_inventory.simulator import SimulationConfig


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Module 04 gap-prediction model ladder on simulator panel."
    )
    parser.add_argument("--config", type=Path, default=Path("configs/simulator.json"))
    parser.add_argument("--output", type=Path, default=Path("reports/day3_model_ladder.md"))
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

    report = run_model_ladder(config, test_days=args.test_days, top_k=args.top_k)
    write_model_ladder_report(args.output, report)
    print(f"Wrote Module 04 model ladder report to {args.output}")


if __name__ == "__main__":
    main()

