# Day 4: count value, optimization benchmarks, Pareto frontier, and associate routing

## What is implemented

1. **Core Seven-Day Planner & Exact Solver Benchmarks** ([src/perpetual_inventory/value_model.py](src/perpetual_inventory/value_model.py), [src/perpetual_inventory/count_optimizer.py](src/perpetual_inventory/count_optimizer.py), [reports/day4_optimizer.md](reports/day4_optimizer.md), [reports/day4_count_plan.csv](reports/day4_count_plan.csv)):
   - Compares Compliance-only (`70` counts, `-$39.24`), Random (`-$24.47`), ABC rotation (`-$26.07`), Top probability (`-$23.15`), Top expected net value (`-$20.85`), Greedy marginal value (`-$21.35`), OR-Tools CP-SAT (`FEASIBLE`, `-$21.35`, `1.3813` gap at 30s limit), and SciPy/HiGHS MILP (`OPTIMAL`, `149` counts, `-$15.55`), plus one-at-a-time assumption sensitivity (`impact_days=14` -> `791` counts, `+$759.65`).
   - All core methods enforce 240 min/day aggregate store capacity, 4-min aisle setup per visited aisle-day, at most once per SKU, and hard 90-day compliance.

2. **Modules 05 & 06 Extensions** ([src/perpetual_inventory/optimization_extensions.py](src/perpetual_inventory/optimization_extensions.py), [reports/day4_extensions.md](reports/day4_extensions.md), [reports/day4_candidates.csv](reports/day4_candidates.csv)):
   - **Category-aware + ghost-shortage value model:** Raises greedy net expected value from `-$21.35` (`108` counts) to **`+$23.37`** (`145` counts), and `+$8.64` (`132` counts) under a chance-constrained lower-CI risk penalty.
   - **Non-submodularity counterexample:** Demonstrates explicitly why fixed `$1.40` aisle setup creates supermodular co-aisle synergy rather than strict submodularity.
   - **Labour-vs-Value Pareto frontier:** Sweeps `120–360 min/day` (`240m`: `$23.37`, `300m`: `$29.76` at `+$11.28/hr` marginal, `360m`: `$30.99` at `+$2.60/hr` marginal). Note: tighter daily caps (`120m`–`180m`) force compliance counts onto more days (`30–35` aisle openings vs `21` at `240m`), increasing total weekly setup labour.
   - **Three-associate skill rostering & in-store aisle routing:** Assigns `151` counts across `W1_General_Fresh` (`119.6m`), `W2_Locked_HBA` (`141.8m`), and `W3_Service_Meat` (`102.1m`), while bay-sequencing cuts weekly aisle travel from `204` steps (risk-ranked order) to **`62` steps**.
   - **Aisle-clustering demonstration:** Day 1 aisle `A34` bundles 4+ SKUs sharing one `$1.40` setup for `$5.24` net value, while isolated `SKU_0110` in unopened aisle `A03` (`-$0.14` net) is skipped.

## Reproduce

```bash
PYTHONPATH=src python3 -m perpetual_inventory.analyze_optimization_extensions --output reports/day4_extensions.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
# With optional exact solvers installed (.venv):
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.optimize_counts --output reports/day4_optimizer.md --plan-csv reports/day4_count_plan.csv --seed 42 --days 730 --skus 1600 --test-days 28 --solver-time-limit 30
```
