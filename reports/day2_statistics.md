# Module 02: Empirical Statistical Analysis (Simulator Panel)

Generated deterministically on `STORE_0001` (`seed=42`, `skus=1600`, `days=730`). All numbers are measured from this run; simulator truth is used strictly for diagnostic attribution.

## Q1. Count likelihood dispersion & zero-inflation

| Category | Mean sales | Variance | Var/Mean (dispersion) | Observed zero rate | Poisson exp(-mean) |
|---|---:|---:|---:|---:|---:|
| Bakery | 1.146 | 1.248 | 1.089 | 0.3359 | 0.3179 |
| Beverages | 1.018 | 1.095 | 1.076 | 0.3762 | 0.3612 |
| Dairy & Eggs | 1.873 | 2.227 | 1.189 | 0.1866 | 0.1537 |
| Fresh Produce | 1.351 | 1.502 | 1.112 | 0.2809 | 0.2589 |
| Frozen | 0.629 | 0.657 | 1.044 | 0.5417 | 0.5331 |
| Health & Beauty | 0.608 | 0.640 | 1.053 | 0.5544 | 0.5446 |
| Household & Cleaning | 0.528 | 0.553 | 1.047 | 0.5973 | 0.5897 |
| Meat & Seafood | 0.847 | 0.910 | 1.074 | 0.4434 | 0.4288 |
| Packaged Grocery | 0.918 | 0.994 | 1.082 | 0.4149 | 0.3991 |
| Snacks & Confectionery | 1.230 | 1.358 | 1.104 | 0.3126 | 0.2922 |

Variance exceeds the mean in every category (overdispersion `> 1.0`), rejecting pure equidispersed Poisson in favour of Negative Binomial or Hurdle/ZIP models.

## Q2. Concrete MAPE failure example

SKU `SKU_0019` (Household & Cleaning) averages `0.27` units/day with `21` zero-sale days in the 28-day window. Raw MAPE is undefined (`0/0` or `|0-p|/0`) on zero days and `74.9%` on positive days, whereas MAE is `0.421` units/day.

## Q5 & Q6. Three zero-sales days attribution & zero-streak power

Across `45688` occurrences of 3 consecutive zero sales with `book >= 5`:
- True zero demand (no material gap): `40221` (88.0%)
- Phantom out-of-stock (`true_on_hand == 0`): `332` (0.7%)
- Misplaced stock (`misplaced_stock == 1`): `312` (0.7%)
- Other partial discrepancy: `4823` (10.6%)

Zero-streak signal on slow movers (`demand_prior in [0.20, 0.40]/day`):

| Streak length k | Theoretical Poisson P(0^k) | Empirical observations | Empirical material-gap PPV |
|---:|---:|---:|---:|
| 3 | 0.4066 | 5290 | 0.1115 |
| 5 | 0.2231 | 2568 | 0.1168 |
| 7 | 0.1225 | 1240 | 0.1218 |
| 10 | 0.0498 | 445 | 0.1191 |
| 14 | 0.0150 | 120 | 0.1167 |

## Q7 & Q8. Sequential change-point detection & Benjamini-Hochberg FDR

| Detector | Mean ARL0 (days) | False alarms / store-week | Mean delay (days) | Gap recall |
|---|---:|---:|---:|---:|
| Standardized CUSUM (k=0.35, h=3.0) | 6.18 | 183.2 | 4.88 | 0.0203 |
| EWMA deficit (lambda=0.2, 0.35*prior) | 7.20 | 116.5 | 8.88 | 0.0233 |

Benjamini-Hochberg at `alpha = 0.05` rejects on average `0.0` SKUs/day (precision `0.0000`), versus fixed daily top-250 precision `0.1461`.

## Q9. Discrete-time survival hazard of material gap onset

| Category | 01-14d hazard | 15-30d hazard | 31-60d hazard | 61-90d+ hazard |
|---|---:|---:|---:|---:|
| Bakery | 0.0017 | 0.0023 | 0.0022 | 0.0014 |
| Beverages | 0.0053 | 0.0055 | 0.0052 | 0.0052 |
| Dairy & Eggs | 0.0023 | 0.0017 | 0.0029 | 0.0000 |
| Fresh Produce | 0.0023 | 0.0029 | 0.0040 | 0.0029 |
| Frozen | 0.0020 | 0.0022 | 0.0028 | 0.0025 |
| Health & Beauty | 0.0090 | 0.0120 | 0.0130 | 0.0150 |
| Household & Cleaning | 0.0022 | 0.0017 | 0.0022 | 0.0020 |
| Meat & Seafood | 0.0030 | 0.0038 | 0.0049 | 0.0028 |
| Packaged Grocery | 0.0018 | 0.0021 | 0.0024 | 0.0025 |
| Snacks & Confectionery | 0.0032 | 0.0034 | 0.0036 | 0.0058 |

## Q10, Q11 & Q12. MNAR selection bias, compliance counts & field trial power

- Simulated legacy selection propensities: A=`0.0333`, B=`0.0166`, C=`0.0111`.
- Count-observed AP: unweighted `0.6511` vs IPW-corrected `0.7177`; Brier: unweighted `0.1164` vs IPW-corrected `0.1245`.
- Quasi-random 90-day compliance counts (`n=5707`): gap rate `0.2276` vs discretionary ABC counts (`n=14354`): gap rate `0.0984`.
- Cluster-randomized store trial (`alpha=0.05`, power=`0.8`, `8` weeks, ANCOVA `R^2=0.64`): **`161` stores/arm** (`322` total) to detect a `1.5%` store-sales lift while preventing aisle spillover.

## Q13, Q14 & Q15. Calibration impact on optimizer, conformal intervals & miscalibration counterexample

| Model calibration | Oracle Brier | 10-bin ECE | Oracle AP | Greedy counts (discretionary) | Net expected value ($) |
|---|---:|---:|---:|---:|---:|
| Uncalibrated logistic | 0.0813 | 0.0499 | 0.6367 | 116 (48) | -23.33 |
| Platt calibrated | 0.0803 | 0.0591 | 0.6367 | 130 (62) | -13.36 |
| Bin/Isotonic calibrated | 0.0744 | 0.0408 | 0.6284 | 176 (108) | 39.07 |

Rolling EnbPI-style conformal prediction (`target=80%`): empirical coverage `0.7982`, mean width `3.51` units, MAE `1.85` units.

**Q15 Counterexample (category-varying miscalibration):** Suppose SKU 1 (Cat A, `$v_1 = \$10$`) has true probability `$p_1 = 0.40$` (true EV `$\$4.00$`) and SKU 2 (Cat B, `$v_2 = \$10$`) has true probability `$p_2 = 0.50$` (true EV `$\$5.00$`). If Cat A probabilities are inflated by `1.5x` (`$\hat{p}_1 = 0.60$`) while Cat B is deflated by `0.7x` (`$\hat{p}_2 = 0.35$`), ranking by `$\hat{p}_i v_i$` selects SKU 1 (`\$6.00 > \$3.50$`), reversing the optimal choice.

## Q16. Hierarchical reconciliation (Bottom-up vs MinT shrinkage)

| Method | SKU MAE | Category daily MAE | Store daily MAE | Daily P@250 |
|---|---:|---:|---:|---:|
| Bottom-up (Platt SKU forecasts) | 0.1913 | 5.56 | 47.48 | 0.5330 |
| MinT-shrinkage reconciled (alpha=0.25) | 0.1877 | 4.41 | 39.41 | 0.5291 |
