# Modules 05 & 06: Value Model & Optimization Extensions

Generated on `STORE_0001` (`seed=42`, `skus=1600`). All monetary figures use synthetic gap probabilities and documented category value priors.

## 1. Category-aware value & submodularity proof/counterexample

- **Uniform value model (greedy):** `108` counts, net `$-21.35`
- **Category-aware + ghost-shortage value (greedy):** `145` counts, net `$23.37`
- **Chance-constrained / robust value (lower CI on p):** `132` counts, net `$8.64`

> Counterexample proving non-submodularity under fixed aisle setup ($1.40): Let SKU1 and SKU2 share aisle A with net_item_value = $1.00 each. F({SKU1}) = $1.00 - $1.40 = -$0.40, so marginal gain of adding SKU1 to {} is -$0.40. Once SKU2 is already in A (F({SKU2}) = -$0.40), adding SKU1 yields F({SKU1, SKU2}) - F({SKU2}) = +$0.60 - (-$0.40) = +$1.00 > -$0.40! Because marginal value *increases* when a co-aisle item is already selected, set value exhibits supermodular synergy within an aisle rather than strict submodularity.

## 2. Labour-vs-Value Pareto frontier (category-aware greedy)

| Daily labour cap (min) | Total counts | Discretionary | Aisles visited | Gross benefit ($) | Total labour ($) | Net value ($) | Marginal $/labour hr |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 120 | 187 | 117 | 35 | 179.78 | 168.24 | 11.54 | n/a |
| 180 | 167 | 97 | 30 | 161.58 | 150.77 | 10.81 | n/a |
| 240 | 145 | 75 | 21 | 146.44 | 123.07 | 23.37 | n/a |
| 300 | 163 | 93 | 21 | 164.74 | 134.98 | 29.76 | 11.28 |
| 360 | 180 | 110 | 21 | 175.91 | 144.92 | 30.99 | 2.60 |

## 3. Three-associate skill rostering, workload balance & aisle routing

- **Selected counts:** `151` (`70` compliance-required), net expected value `$18.62`.
- **Weekly workload by associate:** `W1_General_Fresh`: 119.6 min, `W2_Locked_HBA`: 141.8 min, `W3_Service_Meat`: 102.1 min (max-min spread: `39.7` min).
- **In-store aisle routing:** sequenced aisle visits reduce total aisle index travel from `204` steps (naive risk-ranked order) to **`62` steps** across the week.

| Plan day | Ordered aisle sequence |
|---:|---|
| 1 | A02 -> A05 -> A07 -> A09 -> A11 -> A14 -> A16 -> A23 -> A25 -> A27 -> A29 -> A32 -> A34 -> A38 |
| 2 | A18 -> A20 -> A36 |
| 3 | A10 |
| 4 | A26 -> A34 |
| 5 | A15 |
| 6 | A12 |
| 7 | (none) |

## 4. Aisle-clustering example (why bundles beat isolated items)

On Day 1, aisle `A34` bundles `SKU_1326, SKU_1329, SKU_1332, SKU_1335` (etc.), sharing one `$1.40` setup charge for **`$5.24` net value**. Meanwhile, isolated candidate `SKU_0110` in unopened aisle `A03` would yield **`$-0.14`** after paying a fresh `$1.40` setup fee, so the optimizer correctly skips it.
