# Day 2: demand EDA, statistical decisions, and forecast baseline

## Data status and honest boundary

The M5 competition files are present locally in `m5-forecasting-accuracy/` and are excluded from Git. The downloaded validation sales file was imported as 1,600 deterministically selected CA_1 SKUs over the latest 728 days, producing 1,164,800 daily rows. The generated panel is also ignored by Git. The KaggleHub path remains optional; its attempt in this environment required authentication, so the local file path was used.

M5 records **sales**, not on-hand inventory, shelf availability, or uncensored demand. Its zeros may mean no demand, stockout, or other unobserved mechanisms. Therefore:

- M5 EDA and the included forecasts describe observed sales only.
- An M5-only censoring correction or estimate of lost demand is not identified.
- The simulator's hidden true demand and availability can support a controlled censoring experiment, but that is simulator evidence—not real-retailer validation.
- The EDA and simple empirical baselines now run on M5 observed sales. This repository does not yet contain a LightGBM model or an empirical censor-aware model. Do not claim otherwise.

## EDA and baseline workflow

1. Import a deterministic, category-stratified 1,600-SKU sample for one M5 store over the most recent 728 days.
2. Report category SKU counts, daily mean sales, zero-sales fraction, and mean positive sales. Segment SKU series by average demand interval (ADI) and squared coefficient of variation (CV²):
   - smooth: ADI `< 1.32`, CV² `< 0.49`;
   - erratic: ADI `< 1.32`, CV² `>= 0.49`;
   - intermittent: ADI `>= 1.32`, CV² `< 0.49`;
   - lumpy: ADI `>= 1.32`, CV² `>= 0.49`.
3. Use the last 28 days as a test window. Compare rolling one-step seasonal-naive (lag 7) and trailing-28-day mean forecasts. Every prediction uses only earlier observations; actual test sales may enter the history for a later rolling one-step prediction.
4. Report MAE, pooled WAPE, per-series MASE, and empirical q50/q90 pinball loss. Do not headline MAPE for intermittent series.
5. Add lag/rolling/calendar/price features and a LightGBM baseline after confirming the M5 `calendar.csv` and `sell_prices.csv` alignment; compare on the identical chronological folds. This gradient-boosting baseline is still pending.

The simulator-only oracle-mask diagnostic is runnable without external packages:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.analyze_simulation \
  --output reports/day2_simulation.md --seed 42 --weeks 104 --skus 1600
```

It compares a constant forecast trained on all observed POS sales with one trained only on truly uncensored simulator days, scoring both on latent future demand. The second method has access to hidden availability labels and is deliberately only an oracle ceiling/diagnostic, not a valid production training procedure.

The first 1,600-SKU, 104-week run produced a 34.31% material-gap frequency, exceeding the challenge's rough 3–8% SKU-day reference. A lower-event-rate scenario produced 6.88% on the same seed and horizon. Those scenario rates are now the simulator defaults and are documented in the config; they are tuned to an assignment reference, not estimated from retailer data. Rerun the report after a config or seed change: its result is not a universal simulator property.

The regenerated [reports/day2_simulation.md](reports/day2_simulation.md) reports 1.07% censored SKU-days and a weighted 6.88% material-gap frequency. Material-gap rates are heterogeneous: Health & Beauty is 15.59% and Beverages 12.09%, while the other categories are lower. The overall rate meets the assignment's rough prevalence reference, but category-specific mechanisms still need review rather than assuming every category is calibrated.

On the regenerated run's last 28 days, the constant-mean raw-sales baseline has MAE 0.7540 and WAPE 0.8128 against latent true demand; the oracle uncensored-only mean has MAE 0.7546 and WAPE 0.8134. The small difference is expected with only 1.07% censoring and a smaller sample for the oracle model. It is not evidence that censoring is unimportant. This baseline remains a diagnostic, not a strong demand model.

Reproduce the M5 import and EDA from the downloaded source:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.import_m5 \
  --sales-csv m5-forecasting-accuracy/sales_train_validation.csv \
  --output data/m5_ca1_daily.csv --store CA_1 --skus 1600 --days 728 --seed 42
PYTHONPATH=src python3 -m perpetual_inventory.analyze_m5 \
  --panel data/m5_ca1_daily.csv --output reports/day2_m5_eda.md
```

The generated [M5 EDA report](reports/day2_m5_eda.md) contains the measured figures. Key results from this seeded sample:

| Category | SKUs | Zero-sales fraction | ADI/CV² pattern (smooth / erratic / intermittent / lumpy) |
|---|---:|---:|---|
| FOODS | 754 | 49.00% | 102 / 29 / 460 / 163 |
| HOBBIES | 297 | 68.74% | 4 / 6 / 244 / 42 (1 all-zero series) |
| HOUSEHOLD | 549 | 60.78% | 53 / 5 / 463 / 28 |

On the final 28 days (44,800 rolling one-step forecasts), seasonal-naive lag 7 obtains MAE 1.3349, WAPE 0.8847, and MASE 1.1545. A trailing-28-day mean obtains MAE 1.1090, WAPE 0.7344, and MASE 0.9958. The rolling empirical quantiles have pinball loss 0.5171 at q50 and 0.3440 at q90. These are sales forecasts, not demand forecasts, because on-shelf availability is not in M5.

## Statistical decisions to defend

### 1. Count likelihoods

Daily sales are non-negative integer counts, so Poisson is a meaningful first likelihood, not an automatic final choice. It requires conditional mean equal to conditional variance. A negative binomial permits conditional overdispersion and is a sensible candidate where residual variance exceeds the mean. Zero-inflated Poisson assumes a separate latent always-zero state plus a Poisson count process; a hurdle model separately models any sale and positive sale size. These two mechanisms are not interchangeable, so fit them only when their zero-generating interpretation is defensible. Tweedie is useful for compound nonnegative outcomes with a mass at zero, but is not the natural first choice for integer unit counts.

Choose by rolling-origin held-out log score and calibration, with residual/zero-rate diagnostics by real category and ADI/CV² segment. Do not select a likelihood from an in-sample fit or from a single pooled category. No category-specific likelihood has been selected yet: EDA has run, but a likelihood comparison and calibration study have not. The simulator's Poisson mechanism would make a distribution contest circular.

### 2. Why MAPE fails; decision-aware alternatives

For actual sales `y=0`, percentage error `|y - yhat| / |y|` is undefined. For `y=1`, an error of one unit is 100%, while that same unit error on a 100-unit SKU is 1%. A portfolio with many zero/low-volume days is therefore dominated by infinities or arbitrary zero-handling conventions.

Use MAE/MASE for unit error, WAPE for portfolio volume-weighted error (while noting it can hide poor long-tail performance), and pinball loss for quantiles. If the task is replenishment or count prioritization, the loss should reflect the downstream cost of under- versus over-forecasting; evaluate decision value in addition to generic forecast loss. The analyzer implements MAE, WAPE, MASE, and empirical quantile pinball loss.

### 3. Intermittent-demand methods

Croston separately smooths positive demand sizes and inter-arrival times. SBA applies a bias correction to Croston. TSB updates the probability of a nonzero demand every period, making it more responsive to obsolescence or a changing occurrence rate. Compare all three with a strong feature-based model on the same rolling origins and segment results by ADI/CV². Classical methods can win for sparse, stable series with little cross-series signal and limited training history; a global learner can win when there is useful shared category, price, promotion, or calendar structure. These methods are a next model step; they are not implemented in the current baseline.

### 4. Censoring model

Let latent demand be `D_t`, available units be `A_t`, and observed sales be `Y_t = min(D_t, A_t)`. If `A_t` is known, the likelihood contribution is `P(D_t = Y_t | X_t)` when `Y_t < A_t`, and the right-tail probability `P(D_t >= A_t | X_t)` when `Y_t = A_t`. An availability indicator and an appropriate count likelihood are more natural than a continuous Gaussian Tobit assumption for unit sales. Alternatives include fitting only verified uncensored periods or using EM under explicit assumptions. If availability is unknown—as it is in M5—the latent demand distribution is not identified by sales alone. Any simulator experiment using hidden availability must be labeled oracle-only.

### 5. Three zero-sales days with book stock eight

Plausible causes include true zero demand, phantom book inventory with an empty shelf, stock misplaced in the backroom, shelf replenishment failure, product not ranged/temporarily removed, POS or item-mapping errors, or a store/department closure. Book stock alone cannot distinguish them. Receipt and adjustment events help; shelf scans, e-commerce pick failures, associate checks, and explicit on-shelf availability would be more decisive. The M5 files do not contain these signals.

### 6. Power of a zero streak for 0.3 units/day

Under an idealized independent Poisson demand process with a known, constant rate of 0.3/day and **no censoring**, the probability of zero sales for `k` consecutive days is `exp(-0.3 k)`. It is about 12.2% at 7 days, 5.0% at 10 days, and 1.5% at 14 days. Thus 10 zero days is only a nominal 5% tail event under those strong assumptions; it is not proof of an inventory gap. Rate-estimation uncertainty, seasonality, heterogeneity, and availability censoring change the false-alarm rate. Use a zero-streak feature normalized by expected demand, calibrate it on held-out periods, and do not treat it as a standalone diagnosis.

## Still outstanding for Day 2

- Align M5 calendar and sell-price data for promotion-aware features.
- Add a strong LightGBM quantile baseline and compare it with naive training under a simulated, explicitly labeled censoring mechanism.
- Address the remaining Module 02 questions that influence the design: sequential detection, MNAR/count treatment, calibration, uncertainty, and causal field evaluation. The challenge itself recommends answering the six questions that change the design rather than writing forty ungrounded answers.
