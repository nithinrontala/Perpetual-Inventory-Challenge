# Demand EDA and forecasting baseline

Data source: `data/m5_ca1_daily.csv` (M5 observed sales).

This analysis forecasts observed daily sales. M5 does not include on-hand or shelf-availability labels, so these results do not identify uncensored demand or quantify sales censoring.

## Demand summary

| Category | SKUs | Rows | Mean units/day | Zero-sales fraction | Mean positive units |
|---|---:|---:|---:|---:|---:|
| FOODS | 754 | 548912 | 2.0732 | 0.4900 | 4.0648 |
| HOBBIES | 297 | 216216 | 0.7992 | 0.6874 | 2.5563 |
| HOUSEHOLD | 549 | 399672 | 0.9541 | 0.6078 | 2.4325 |

### ADI/CV² SKU counts

| Category | Smooth | Erratic | Intermittent | Lumpy | All-zero |
|---|---:|---:|---:|---:|---:|
| FOODS | 102 | 29 | 460 | 163 | 0 |
| HOBBIES | 4 | 6 | 244 | 42 | 1 |
| HOUSEHOLD | 53 | 5 | 463 | 28 | 0 |

## Rolling-origin one-step forecasts

Each SKU uses its final test window. A prediction for day `t` uses only that SKU's observations before `t`; test observations become available for later rolling one-step predictions. WAPE is pooled by volume; MASE is averaged by series. Both methods forecast observed sales, not latent demand.

| Method / metric | MAE | WAPE | MASE | Test observations |
|---|---:|---:|---:|---:|
| seasonal_naive_7 | 1.3349 | 0.8847 | 1.1545 | 44800 |
| trailing_mean_28 | 1.1090 | 0.7344 | 0.9958 | 44800 |

Empirical rolling-window pinball loss: q50=0.5171, q90=0.3440 (n=44800).

## Interpretation and limits

- MAPE is not reported: it is undefined for zero actual sales and unstable for intermittent low-volume series.
- The M5 panel has no availability indicator. A censoring-aware demand model cannot be identified from these fields alone; use the simulator for a clearly labeled oracle-mask experiment or obtain availability signals before claiming a deployable correction.
- These simple baselines are an initial benchmark, not the required strong gradient-boosting baseline. Compare a lag/rolling/calendar/price LightGBM model next, using the same chronological folds and covariates.
