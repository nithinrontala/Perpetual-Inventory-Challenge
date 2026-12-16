# Day 3: simulated inventory-gap risk baseline

This is a deterministic simulator experiment, not evidence of real-store performance. M5 contains sales but no inventory-gap labels, so this gap model is trained and evaluated only on the synthetic inventory simulator.

- Seed: 42; SKUs: 1600; training period: 700 days; test period: 28 days from 2025-12-01.
- Training uses 19,243 labels observed at simulated counts only (2,105 positive).
- Test includes 44,800 oracle-labeled SKU-days and 763 count-observed labels.
- Daily capacity metric: precision@250 on oracle test rows.

## Held-out simulator-oracle comparison

Every test SKU-day is scored against simulator truth. This is an oracle evaluation that would not be available in a retailer. Average precision is reported as the PR-AUC-style ranking metric; the random baseline's expected precision is the test prevalence.

| Method | Rows | Gap prevalence | Average precision | Precision@k | Brier | 10-bin ECE |
|---|---:|---:|---:|---:|---:|---:|
| Random | 44,800 | 0.0795 | 0.0783 | 0.0766 | n/a | n/a |
| ABC priority | 44,800 | 0.0795 | 0.0599 | 0.0347 | n/a | n/a |
| High recent sales | 44,800 | 0.0795 | 0.0609 | 0.0350 | n/a | n/a |
| Low book stock | 44,800 | 0.0795 | 0.2516 | 0.1773 | n/a | n/a |
| Zero streak / demand | 44,800 | 0.0795 | 0.0893 | 0.0990 | n/a | n/a |
| Logistic regression | 44,800 | 0.0795 | 0.3361 | 0.2130 | 0.0686 | 0.0469 |

## Held-out count-observed labels

This cohort is selected by the simulator's legacy ABC count schedule and is therefore missing-not-at-random. Its metrics are not a representative estimate of all SKU-days; precision@k is omitted because only a small subset is counted on any date.

| Method | Counted rows | Positive labels | Prevalence | Average precision | Brier | 10-bin ECE |
|---|---:|---:|---:|---:|---:|---:|
| Random | 763 | 90 | 0.1180 | 0.1167 | n/a | n/a |
| ABC priority | 763 | 90 | 0.1180 | 0.0942 | n/a | n/a |
| High recent sales | 763 | 90 | 0.1180 | 0.0862 | n/a | n/a |
| Low book stock | 763 | 90 | 0.1180 | 0.3371 | n/a | n/a |
| Zero streak / demand | 763 | 90 | 0.1180 | 0.1359 | n/a | n/a |
| Logistic regression | 763 | 90 | 0.1180 | 0.3763 | 0.0964 | 0.0230 |

## Oracle results by category

| Category | SKU-days | Gap prevalence | Logistic average precision | Brier | 10-bin ECE |
|---|---:|---:|---:|---:|---:|
| Fresh Produce | 3,360 | 0.0298 | 0.2715 | 0.0300 | 0.0431 |
| Dairy & Eggs | 2,520 | 0.0190 | 0.1955 | 0.0198 | 0.0435 |
| Meat & Seafood | 3,080 | 0.0656 | 0.5363 | 0.0565 | 0.0928 |
| Bakery | 1,960 | 0.0117 | 0.7916 | 0.0158 | 0.0720 |
| Frozen | 4,200 | 0.0724 | 0.3580 | 0.0646 | 0.0493 |
| Packaged Grocery | 11,200 | 0.0425 | 0.1739 | 0.0422 | 0.0463 |
| Beverages | 5,040 | 0.1623 | 0.2166 | 0.1400 | 0.0584 |
| Snacks & Confectionery | 4,480 | 0.0754 | 0.2174 | 0.0675 | 0.0248 |
| Household & Cleaning | 3,920 | 0.0699 | 0.4648 | 0.0617 | 0.0584 |
| Health & Beauty | 5,040 | 0.1940 | 0.6218 | 0.1439 | 0.0883 |

## Interpretation and boundaries

- This baseline predicts the next day's pre-count material-gap label from the preceding day's close. Features use only that preceding observable row and earlier history: pre-count book balance, POS sales, receipts, metadata, trailing sales, zero streak, and the previous count's adjustment. The target day's observations, count adjustment, post-count book balance, and all truth columns are excluded from predictors.
- Logistic regression is trained on count-observed labels only, then tested separately on selected count labels and the full oracle population. Count-label results inherit ABC selection bias.
- Brier score and calibration error are diagnostics, not proof of production calibration. The logistic probabilities are not calibrated on a representative real-world sample.
- This Day 3 baseline does not implement LightGBM, DLinear, TFT, signed-gap regression, a causal evaluation, or a deployable censor-aware demand model. M5 cannot supply the missing availability or gap labels.
