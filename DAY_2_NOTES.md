# Day 2: demand EDA, statistical decisions, and simulator diagnostics

## Data status and honest boundary

M5 provides recorded **sales** (`data/m5_ca1_daily.csv`), not on-hand inventory, shelf availability, or uncensored demand. Its zeros may represent zero demand, stockout, or unrecorded friction. Therefore:

- M5 EDA and M5 sales baselines ([reports/day2_m5_eda.md](reports/day2_m5_eda.md)) describe observed sales only.
- An optional simulator mode uses a 365-day pre-simulation warm-up window for demand priors and injects subsequent M5 recorded sales as a demand-path proxy (`--demand-source-csv`). All gap labels remain simulator-generated.
- All latent demand, censoring, and gap-attribution diagnostics in [reports/day2_simulation.md](reports/day2_simulation.md) and [reports/day2_statistics.md](reports/day2_statistics.md) use the seeded 1,600-SKU × 730-day simulator (`seed=42`).

## Simulator censoring diagnostic & mechanism ablations

On the seeded 730-day simulator run (`1,168,000` store-SKU-days), overall censoring is `1.59%` and material-gap prevalence is `9.25%` (elevated in Health & Beauty at `26.73%` due to compound theft + the day-400 shrink wave, and Beverages at `12.70%` due to DSD discrepancies). Mechanism ablations in [reports/day2_simulation.md](reports/day2_simulation.md) confirm each generative stream drives distinct behaviour:

- Disabling theft (`theft_rate_multiplier=0`) drops material-gap prevalence from `9.25%` to `6.47%` (`mean |G|` from `0.7951` to `0.6211`).
- Disabling receiving / DSD / POS mis-scan errors drops material-gap prevalence to `4.05%` (`mean |G|` to `0.2649`).
- Disabling the day-400 HBA shrink regime and day-550 receiving regime drops prevalence to `7.80%`.
- Disabling misplaced stock drops censoring from `1.59%` to `1.43%` while leaving book-record accuracy almost unchanged (`9.29%` vs `9.25%`), confirming that **record accuracy and on-shelf availability diverge**.

## M5 observed-sales EDA & ADI/CV² quadrants

Key measured figures from [reports/day2_m5_eda.md](reports/day2_m5_eda.md) (1,600 deterministic `CA_1` SKUs, 728 days):

| Category | SKUs | Zero-sales fraction | Smooth / Erratic / Intermittent / Lumpy |
|---|---:|---:|---|
| FOODS | 754 | 49.00% | 102 / 29 / 460 / 163 |
| HOBBIES | 297 | 68.74% | 4 / 6 / 244 / 42 (1 all-zero) |
| HOUSEHOLD | 549 | 60.78% | 53 / 5 / 463 / 28 |

On the final 28 days (`44,800` rolling one-step forecasts), trailing-28-day mean obtains MAE `1.1090`, WAPE `0.7344`, MASE `0.9958`, and empirical pinball loss `0.5171` (q50) / `0.3440` (q90), beating seasonal-naive lag 7 (`MAE 1.3349`).

## Empirical answers to Module 02 statistical questions (Q1–Q16)

All empirical tables below are reproduced by `PYTHONPATH=src python3 -m perpetual_inventory.analyze_statistics --output reports/day2_statistics.md --seed 42 --days 730 --skus 1600 --test-days 28` and recorded in [reports/day2_statistics.md](reports/day2_statistics.md).

### Demand & distribution (Q1–Q3)

1. **Count likelihoods:** Across all 10 categories, variance exceeds the mean (`dispersion = 1.044` in Frozen to `1.189` in Dairy & Eggs) and observed zeros exceed equidispersed Poisson `exp(-mean)` (`0.1866` vs `0.1537` in Dairy & Eggs). Negative Binomial or Hurdle/ZIP fits better than Poisson, selected by out-of-sample rolling log-score and PIT/zero-rate calibration per category and ADI/CV² segment.
2. **Why MAPE fails:** On simulated low-volume `SKU_0019` (Household & Cleaning, `0.27` units/day, `21` zero-sale days in 28d), raw MAPE is undefined on 75% of days and `74.9%` on non-zero days, whereas MAE is `0.421`. Use MAE/MASE for unit error, WAPE for volume-weighted error, and pinball loss for quantile decisions.
3. **Intermittent methods (Croston / SBA / TSB vs GBDT):** Evaluated empirically in Module 03 ([reports/day3_demand_forecasting.md](reports/day3_demand_forecasting.md)) segmented by ADI/CV². Classical smoothers remain competitive on ultra-sparse stationary series; global GBDT wins when price, promo, and calendar covariates carry cross-SKU signal.

### Censoring & identification (Q4–Q6)

4. **Censoring model:** Observed sales `Y_t = min(D_t, A_t)`. With an availability indicator `A_t`, likelihood is `P(D_t = Y_t)` when `Y_t < A_t` and `P(D_t >= A_t)` when `Y_t = A_t` (more faithful to integer unit counts than continuous Gaussian Tobit). Module 03 compares naive raw-sales GBDT, observable censoring-aware GBDT, and oracle uncensored GBDT.
5. **Identification challenge (3 zero-sales days with book >= 5):** Across `45,688` observed occurrences in the simulator: `88.0%` (`40,221`) are true zero demand, `10.6%` (`4,823`) are other partial discrepancies, `0.7%` (`332`) are phantom stockouts (`true_on_hand == 0`), and `0.7%` (`312`) are misplaced stock. Book stock alone cannot separate these; e-commerce pick failures, shelf-camera/weight sensors, and associate backroom scans are the highest-value product instrumentation.
6. **Zero-streak statistical power (0.3 units/day):** Under Poisson(`0.3`), `P(0^k) = exp(-0.3k)` gives `12.25%` at `k=7`, `4.98%` at `k=10`, and `1.50%` at `k=14`. In the simulator (`demand_prior in [0.20, 0.40]`), raw zero-streak PPV stays around `11.2%–12.2%` across `k = 3..14` because natural zero streaks dominate slow movers—confirming why `zero_streak / expected_demand` must be paired with category, count age, and receipt features.

### Sequential detection, FDR & survival (Q7–Q9)

7. **Sequential change-point detection:** Standardized deficit CUSUM (`k=0.35, h=3.0`) achieves `ARL_0 = 6.18` days (`183.2` false alarms/store-week, `4.88d` mean delay); EWMA (`lambda=0.2, 0.35*prior`) achieves `ARL_0 = 7.20` days (`116.5` false alarms/store-week, `8.88d` delay). Univariate sales-only change-point detectors waste too many counts on low-volume noise unless combined with book/count-age features.
8. **Benjamini–Hochberg FDR vs fixed capacity:** Applying BH (`alpha = 0.05`) across 1,600 daily Poisson zero-streak p-values rejects `0.0` SKUs/day because single-item p-values cannot clear `0.05 * rank / 1600`. Fixed top-250 capacity ranking achieves `0.1461` precision from zero-streak alone (and `0.53+` with tabular ML)—making FDR control the wrong frame for a fixed daily labour budget.
9. **Discrete-time survival hazard:** Empirical gap-onset hazard climbs steadily with days since count in high-shrink categories (`Health & Beauty`: `0.0090` at `01–14d` → `0.0120` at `15–30d` → `0.0130` at `31–60d` → `0.0150` at `61–90d+`), whereas `Dairy & Eggs` stays near `0.0023`. This supports shorter dynamic count intervals for high-hazard categories rather than uniform ABC rotation.

### Labels & causality (Q10–Q12)

10. **MNAR selection bias & IPW:** Legacy ABC selection propensities are `A=0.0333`, `B=0.0166`, `C=0.0111`. Reweighting count-observed test labels with `1 / propensity` shifts Average Precision from `0.6511` (unweighted) to `0.7177` (IPW-corrected) and Brier from `0.1164` to `0.1245`. If legacy policy had zero overlap (`propensity = 0`) on a segment, IPW breaks down—motivating `5%` randomized exploration.
11. **Treatment reset & quasi-random compliance:** Because counting resets `G -> 0`, training features exclude target-day counts/adjustments. Notably, quasi-random 90-day compliance counts (`n=5,707`) exhibit a `22.76%` material-gap rate vs `9.84%` on discretionary ABC counts (`n=14,354`) because slow/high-shrink C-items accumulate uncounted drift up to 90 days.
12. **Field experiment design:** Randomize at the **store cluster** level (eliminating within-aisle substitution & labour-pool spillover). With 4-week pre-period ANCOVA (`R^2 = 0.64`), `alpha = 0.05`, `80%` power, `8`-week duration, and `CV = 0.08`, detecting a `1.5%` store-sales lift requires **`161` stores per arm (`322` total)** while keeping compliance and 5% exploration active in both arms.

### Calibration, conformal bounds & hierarchy (Q13–Q16)

13. **Calibration impact on optimizer output:** Improving calibration materially alters downstream count plans: uncalibrated logistic (`Brier 0.0813`, `ECE 0.0499`) selects `116` counts (`-$23.33` net); Platt calibration (`Brier 0.0803`) selects `130` counts (`-$13.36`); bin/isotonic calibration (`Brier 0.0744`, `ECE 0.0408`) selects `176` counts (`+$39.07` net).
14. **Time-series conformal intervals (EnbPI-style):** Standard split conformal fails under temporal drift and dependence; using a rolling window of recent out-of-sample residuals (`n=3,200`) for signed-gap prediction achieves **`79.82%` empirical coverage** vs the `80%` target (`mean width 3.51` units, `MAE 1.85` units).
15. **Category-varying miscalibration counterexample:** Even with linear objective `sum p_i v_i x_i`, category-dependent scale distortion reverses optimal selection (e.g., inflating Cat A by `1.5x` and deflating Cat B by `0.7x` flips `0.40 * $10 < 0.50 * $10` into `$6.00 > $3.50`).
16. **Hierarchical reconciliation (MinT shrinkage):** Reconciling daily SKU probabilities toward category/store shrinkage targets (`alpha=0.25`) cuts category daily MAE (`5.56 -> 4.41`), store daily MAE (`47.48 -> 39.41`), and SKU MAE (`0.1913 -> 0.1877`), with a slight trade-off on SKU daily P@250 (`0.5330 -> 0.5291`). Coherence helps aggregate budgeting but is not strictly required for SKU-level ranking.
