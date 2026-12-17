"""Run an oracle-labeled demand-censoring diagnostic on a seeded simulation."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from perpetual_inventory.simulation_analysis import (
    analyze_simulation,
    run_simulator_ablations,
    write_simulation_report,
)
from perpetual_inventory.simulator import SimulationConfig


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze censoring on synthetic inventory truth."
    )
    parser.add_argument("--output", type=Path, default=Path("reports/day2_simulation.md"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--weeks", type=int, default=104)
    parser.add_argument("--days", type=int)
    parser.add_argument("--skus", type=int, default=1600)
    parser.add_argument("--test-days", type=int, default=28)
    args = parser.parse_args()

    config = SimulationConfig(
        seed=args.seed,
        start_date=date(2024, 1, 1),
        weeks=args.weeks,
        simulation_days=args.days,
        sku_count=args.skus,
    )
    categories, summary = analyze_simulation(config, test_days=args.test_days)
    ablations = run_simulator_ablations(config)
    write_simulation_report(args.output, categories, summary, ablations=ablations)
    print(f"Wrote simulator-only censoring analysis to {args.output}")
    print(
        f"SKUs={summary['skus']}, train_days={summary['train_days']}, "
        f"test_days={summary['test_days']}, "
        f"censoring_fraction={summary['censoring_fraction']:.4f}, "
        f"material_gap_fraction={summary['material_gap_fraction']:.4f}"
    )


if __name__ == "__main__":
    main()
