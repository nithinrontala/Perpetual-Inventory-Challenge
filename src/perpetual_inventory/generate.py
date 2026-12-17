"""Command-line entry point for generating the Day 1 demo panel."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from perpetual_inventory.simulator import SimulationConfig, write_panel


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate seeded inventory demo data.")
    parser.add_argument("--config", type=Path, default=Path("configs/simulator.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/demo"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--weeks", type=int)
    parser.add_argument("--days", type=int)
    parser.add_argument("--skus", type=int)
    parser.add_argument("--demand-source-csv", type=Path)
    parser.add_argument("--demand-source-store")
    parser.add_argument("--demand-warmup-days", type=int)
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
    observed_path, truth_path = write_panel(config, args.output_dir)
    print(f"Wrote {observed_path} and {truth_path}")
    print(f"Seed={config.seed}, SKUs={config.sku_count}, days={config.day_count}")
    if config.demand_source_csv is not None:
        print(
            f"Demand input=M5 sales proxy, store={config.demand_source_store}, "
            f"warmup_days={config.demand_warmup_days}"
        )


if __name__ == "__main__":
    main()
