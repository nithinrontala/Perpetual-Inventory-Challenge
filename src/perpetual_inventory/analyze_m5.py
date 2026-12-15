"""Run demand EDA and rolling-origin baselines on an imported M5 panel."""

from __future__ import annotations

import argparse
from pathlib import Path

from perpetual_inventory.demand_analysis import analyze_panel, write_analysis_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze a long-form daily sales CSV.")
    parser.add_argument("--panel", type=Path, default=Path("data/m5_ca1_daily.csv"))
    parser.add_argument("--output", type=Path, default=Path("reports/day2_m5_eda.md"))
    parser.add_argument("--test-days", type=int, default=28)
    args = parser.parse_args()

    category_stats, forecast_metrics = analyze_panel(
        args.panel, test_days=args.test_days
    )
    write_analysis_report(
        args.output,
        category_stats,
        forecast_metrics,
        source_description=f"`{args.panel}` (M5 observed sales)",
    )
    print(f"Wrote demand analysis to {args.output}")


if __name__ == "__main__":
    main()
