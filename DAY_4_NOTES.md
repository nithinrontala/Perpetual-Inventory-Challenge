# Day 4: count value and seven-day optimization

## What is implemented

The Day 4 command uses the Day 3 logistic model to score each SKU for the day after the simulated history ends. It assigns a single probability to each candidate for the full planning week, estimates an expected count value, reports a zero-action reference (infeasible when compliance counts are due), and compares feasible seven-day schedules from:

- compliance-only counts;
- seeded random ranking;
- simulated ABC rotation;
- top material-gap probability;
- top expected item net value;
- greedy marginal net value per added minute;
- OR-Tools CP-SAT;
- SciPy's HiGHS-backed mixed-integer linear optimizer.

All methods use the same items, seven-day horizon, 240-minute daily aggregate capacity, four-minute setup per aisle/day, no repeat counts within the horizon, and hard 90-day compliance deadlines. Exact solvers additionally report status, incumbent, best bound, and gap where available. Infeasibility or timeout is not silently replaced by another plan.

The `reports/day4_count_plan.csv` file contains the selected item schedule with date, aisle, category, risk, expected gross benefit, item labour cost, net item value, duration, and compliance status.

## Value formula and assumptions

The current classifier predicts a material gap but not its sign or magnitude. The prototype therefore uses this explicitly assumed, phantom-only gross benefit:

`gap probability × phantom-gap share × recovery probability × remaining impact days × daily demand prior × unit margin`

Defaults are a 50% phantom share, 70% count recovery, 3.5 impact days, and $0.35 per labour minute. These are working assumptions, not retailer facts. The 3.5-day impact is a rough placeholder tied to the simulator's weekly replenishment cadence. Item labour is subtracted once from item value; aisle setup labour is charged once per aisle/day in the optimizer. No extra false-positive penalty is added because labour is already charged. Gap magnitude is omitted to avoid multiplying it by demand-at-risk again.

The report includes one-at-a-time HiGHS sensitivity runs for impact duration (3.5/14/30 days), phantom share (25%/50%/75%), and recovery probability (40%/70%/100%). Counts that are required for compliance are separated from discretionary counts, so the reader can see whether the plan changes when assumptions change.

For the seeded default 730-day run after the expanded simulator mechanisms, the selected schedule contains 149 counts (70 compliance-required and 79 discretionary) and has an assumption-driven net expected value of -$15.55. The HiGHS MILP is optimal and beats the best practical heuristic in this run (top expected item net value at -$20.85) by $5.30. Increasing only the assumed impact duration to 14 days changes the MILP plan to 791 counts (721 discretionary) and +$759.65. This large swing is evidence that the value estimate is dominated by an unmeasured persistence assumption; it is not evidence that the retailer would earn either amount.

The no-count reference is $0 but violates the 90-day compliance floor for 70 items, so it is not a feasible operating plan. The feasible compliance-only plan has 70 counts and estimated net value of -$39.24. The selected schedule is $23.69 higher than that reference. CP-SAT returned a feasible, time-limited incumbent on the base run; HiGHS reported optimality. These are assumption-driven simulator results, not business performance.

The assumptions intentionally produce a conservative, incomplete value model: ghost-shortage benefits are omitted; the same one-day gap probability is held constant throughout the week; future promotions, receipts, and risk changes are not forecast; and recovery is not category-specific. A model that predicts signed gap probability and expected magnitude, better persistence estimates, and sensitivity runs are needed before interpreting the dollars as business value.

## Constraints and simplifying scope

The planners enforce aggregate store capacity, counting and setup minutes, the 90-day compliance floor, and at most one count per SKU in the horizon. Three associates are not assigned individually because the assignment provides no per-associate weekday availability matrix. The 240-minute aggregate budget is enforced instead; associate shifts, skills, workload balancing, routing, and category minimums remain unimplemented.

The marginal greedy planner is a transparent heuristic, not a claimed `(1 - 1/e)` submodular guarantee. Aisle setup is a fixed shared cost that creates interactions between selected items; the current net objective has not been proven submodular.

## Reproduce

Install optional solver packages and run from the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-optimization.txt
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.optimize_counts \
  --output reports/day4_optimizer.md --plan-csv reports/day4_count_plan.csv \
  --seed 42 --days 730 --skus 1600 --test-days 28 --solver-time-limit 30
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```

The exact metrics and plan are generated in [reports/day4_optimizer.md](reports/day4_optimizer.md) and [reports/day4_count_plan.csv](reports/day4_count_plan.csv). They are specific to the seed, simulator, assumptions, and solver settings.
