"""Build and compare Day 4 seven-day cycle-count plans."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

from perpetual_inventory.count_optimizer import (
    PlanResult,
    build_compliance_plan,
    build_greedy_plan,
    build_ranked_plan,
    solve_cp_sat,
    solve_milp,
    write_optimization_report,
    write_plan_csv,
)
from perpetual_inventory.gap_model import analyze_gap_model
from perpetual_inventory.simulator import SimulationConfig
from perpetual_inventory.value_model import (
    ValueAssumptions,
    estimate_all_count_values,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Estimate count value and optimize a seven-day count plan."
    )
    parser.add_argument("--config", type=Path, default=Path("configs/simulator.json"))
    parser.add_argument("--output", type=Path, default=Path("reports/day4_optimizer.md"))
    parser.add_argument(
        "--plan-csv", type=Path, default=Path("reports/day4_count_plan.csv")
    )
    parser.add_argument("--seed", type=int)
    parser.add_argument("--weeks", type=int)
    parser.add_argument("--days", type=int)
    parser.add_argument("--skus", type=int)
    parser.add_argument("--demand-source-csv", type=Path)
    parser.add_argument("--demand-source-store")
    parser.add_argument("--demand-warmup-days", type=int)
    parser.add_argument("--test-days", type=int, default=28)
    parser.add_argument("--top-k", type=int, default=250)
    parser.add_argument("--solver-time-limit", type=float, default=30.0)
    parser.add_argument("--phantom-share", type=float, default=0.5)
    parser.add_argument("--recovery-probability", type=float, default=0.7)
    parser.add_argument("--impact-days", type=float, default=3.5)
    parser.add_argument("--labour-cost-per-minute", type=float, default=0.35)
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

    assumptions = ValueAssumptions(
        phantom_gap_share=args.phantom_share,
        recovery_probability=args.recovery_probability,
        remaining_impact_days=args.impact_days,
        labour_cost_per_minute=args.labour_cost_per_minute,
    )
    model_result = analyze_gap_model(
        config, test_days=args.test_days, top_k=args.top_k
    )
    count_values = estimate_all_count_values(
        model_result.planning_candidates, assumptions
    )

    results: list[PlanResult] = [
        build_compliance_plan(count_values, assumptions),
        build_ranked_plan(
            count_values, assumptions, priority="random", seed=config.seed
        ),
        build_ranked_plan(count_values, assumptions, priority="abc"),
        build_ranked_plan(count_values, assumptions, priority="probability"),
        build_ranked_plan(count_values, assumptions, priority="net_value"),
        build_greedy_plan(count_values, assumptions),
        solve_cp_sat(
            count_values,
            assumptions,
            time_limit_seconds=args.solver_time_limit,
            seed=config.seed,
        ),
        solve_milp(
            count_values, assumptions, time_limit_seconds=args.solver_time_limit
        ),
    ]
    base_milp = next(result for result in results if result.method == "MILP / HiGHS")
    sensitivity_results: list[tuple[str, float, PlanResult]] = []
    sensitivity_scenarios = (
        ("impact days", "remaining_impact_days", (3.5, 14.0, 30.0)),
        ("phantom share", "phantom_gap_share", (0.25, 0.5, 0.75)),
        ("recovery probability", "recovery_probability", (0.4, 0.7, 1.0)),
    )
    for label, field_name, values in sensitivity_scenarios:
        for value in values:
            scenario_assumptions = replace(assumptions, **{field_name: value})
            if scenario_assumptions == assumptions:
                scenario_result = base_milp
            else:
                scenario_values = estimate_all_count_values(
                    model_result.planning_candidates, scenario_assumptions
                )
                scenario_result = solve_milp(
                    scenario_values,
                    scenario_assumptions,
                    time_limit_seconds=args.solver_time_limit,
                )
            sensitivity_results.append((label, value, scenario_result))

    plan_start = date.fromisoformat(model_result.planning_date)
    write_optimization_report(
        args.output,
        results,
        count_values,
        assumptions,
        plan_start,
        sensitivity_results,
        demand_source=model_result.demand_source,
    )
    feasible = [result for result in results if result.feasible]
    if not feasible:
        statuses = ", ".join(f"{result.method}: {result.status}" for result in results)
        raise RuntimeError(f"no feasible plan was produced ({statuses})")
    best_plan = max(
        feasible,
        key=lambda result: (
            (
                float("-inf")
                if result.objective_value is None
                else result.objective_value
            ),
            result.status == "OPTIMAL",
            result.method == "MILP / HiGHS",
        ),
    )
    write_plan_csv(
        args.plan_csv, best_plan, count_values, plan_start, assumptions
    )
    print(f"Wrote plan comparison to {args.output}")
    print(f"Wrote {best_plan.selected_count} counts to {args.plan_csv}")
    print(
        f"Best plan={best_plan.method}, status={best_plan.status}, "
        f"net expected value=${best_plan.objective_value:.2f}"
    )


if __name__ == "__main__":
    main()
