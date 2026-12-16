# Day 4: count value and seven-day plan

All model probabilities are simulator-only. The value model uses explicit placeholder assumptions and estimates phantom-gap margin protected; it is not measured retailer ROI and excludes ghost-shortage benefits.

Plan starts: 2025-12-29.

## Value assumptions

- Share of material gaps treated as phantom: 50% (assumed).
- Probability a count resolves the issue: 70% (assumed).
- Remaining impact duration: 3.5 days (assumed).
- Labour: $0.35/minute (placeholder from PROBLEM.md).
- Capacity: 240 minutes/day; 4.0 minutes per aisle/day; 7 days; compliance interval 90 days.

For SKU i, gross benefit is `P(material gap) × phantom share × recovery probability × impact days × daily demand prior × unit margin`. The count's item labour is subtracted once in item net value. Aisle setup labour is charged once per visited aisle/day in the optimizer objective. Gap magnitude is not multiplied in because daily demand at risk already converts the assumed impact duration into units; no ghost-shortage value or additional false-positive penalty is claimed.

## Feasible-plan comparison

| Method | Status | Counts | Compliance due / selected | Net expected value ($) | Net $/labour hour | Max day minutes | Solve seconds | Bound ($) | Gap |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Random | FEASIBLE | 81 | 66 / 66 | -62.91 | -15.19 | 140.91 | 0.014 | n/a | n/a |
| ABC rotation | FEASIBLE | 81 | 66 / 66 | -62.91 | -15.19 | 140.91 | 0.013 | n/a | n/a |
| Top probability | FEASIBLE | 81 | 66 / 66 | -62.91 | -15.19 | 140.91 | 0.013 | n/a | n/a |
| Top expected net value | FEASIBLE | 81 | 66 / 66 | -62.91 | -15.19 | 140.91 | 0.014 | n/a | n/a |
| Greedy marginal value | FEASIBLE | 81 | 66 / 66 | -62.91 | -15.19 | 140.91 | 0.097 | n/a | n/a |
| CP-SAT | OPTIMAL | 81 | 66 / 66 | -62.91 | -15.19 | 140.91 | 14.101 | -62.91 | 0.0000 |
| MILP / HiGHS | OPTIMAL | 81 | 66 / 66 | -62.91 | -15.19 | 140.91 | 0.235 | -62.91 | 0.0000 |

## Sensitivity to value assumptions

Each row reruns the HiGHS MILP with one assumption changed and the other two held at their configured values. `Discretionary` counts exclude compliance-required items; all scenario values remain assumption-driven.

| Changed assumption | Value | Status | Counts | Discretionary | Net expected value ($) | Best bound ($) | Gap | Solve seconds |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| impact days | 3.50 | OPTIMAL | 81 | 15 | -62.91 | -62.91 | 0.0000 | 0.235 |
| impact days | 14.00 | OPTIMAL | 524 | 458 | 207.93 | 210.00 | 0.0100 | 0.601 |
| impact days | 30.00 | FEASIBLE | 809 | 743 | 1037.35 | 1042.68 | 0.0051 | 30.113 |
| phantom share | 0.25 | OPTIMAL | 66 | 0 | -73.07 | -73.07 | 0.0000 | 0.187 |
| phantom share | 0.50 | OPTIMAL | 81 | 15 | -62.91 | -62.91 | 0.0000 | 0.235 |
| phantom share | 0.75 | OPTIMAL | 116 | 50 | -47.40 | -47.40 | 0.0000 | 0.217 |
| recovery probability | 0.40 | OPTIMAL | 66 | 0 | -71.92 | -71.92 | 0.0000 | 0.190 |
| recovery probability | 0.70 | OPTIMAL | 81 | 15 | -62.91 | -62.91 | 0.0000 | 0.235 |
| recovery probability | 1.00 | OPTIMAL | 110 | 44 | -49.94 | -49.94 | 0.0000 | 0.211 |

## Selected plan: MILP / HiGHS

The detailed item assignments are in the companion CSV. Daily totals include item minutes and one setup charge per visited aisle.

| Day | Date | Counts | Aisles | Item minutes | Setup minutes | Total minutes | Expected gross benefit ($) | Net value ($) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2025-12-29 | 43 | 12 | 92.91 | 48.00 | 140.91 | 11.07 | -38.26 |
| 2 | 2025-12-30 | 14 | 4 | 25.02 | 16.00 | 41.02 | 4.56 | -9.81 |
| 3 | 2025-12-31 | 24 | 5 | 46.55 | 20.00 | 66.55 | 8.45 | -14.84 |
| 4 | 2026-01-01 | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| 5 | 2026-01-02 | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| 6 | 2026-01-03 | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| 7 | 2026-01-04 | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
