# Module 03: Demand Forecasting Under Censoring

Rolling-origin holdout on `STORE_0001` (`seed=42`, `skus=1600`, `train_days=702`, `test_days=28`, simulator censoring=`0.0159`, GBDT backend=`pure_python_gbdt`). All forecasts use strictly pre-day `<= t-1` sales and known-future day `t` price/promo/calendar covariates; evaluation is scored against true latent demand on the simulator panel.

## Overall & conditional forecast benchmark

| Model | MAE | WAPE | MASE | q50 pinball | q90 pinball | MAE (no gap) | MAE (during gap) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Seasonal naive (lag 7) | 1.0046 | 1.0216 | 1.0058 | 0.5023 | 0.3683 | 1.0245 | 0.8749 |
| Trailing 28d mean | 0.7913 | 0.8047 | 0.8065 | 0.3960 | 0.2102 | 0.8032 | 0.7136 |
| ETS (SES) | 0.8149 | 0.8288 | 0.8286 | 0.4092 | 0.2232 | 0.8276 | 0.7324 |
| Croston | 0.7990 | 0.8126 | 0.8141 | 0.4002 | 0.2120 | 0.8115 | 0.7181 |
| SBA (Syntetos-Boylan) | 0.7914 | 0.8048 | 0.8063 | 0.3976 | 0.2122 | 0.8035 | 0.7128 |
| TSB | 0.8020 | 0.8156 | 0.8164 | 0.4022 | 0.2161 | 0.8143 | 0.7220 |
| GBDT (naive raw sales) | 0.7819 | 0.7952 | 0.8008 | 0.3905 | 0.2039 | 0.7929 | 0.7106 |
| GBDT (censoring-aware) | 0.7839 | 0.7971 | 0.8026 | 0.3913 | 0.2041 | 0.7949 | 0.7120 |
| GBDT (oracle uncensored) | 0.7830 | 0.7963 | 0.8020 | 0.3910 | 0.2036 | 0.7940 | 0.7116 |

## ADI/CV² quadrant breakdown (SBA vs TSB vs Censoring-aware GBDT)

| Quadrant | SKUs | SBA MAE | TSB MAE | Censoring-aware GBDT MAE |
|---|---:|---:|---:|---:|
| smooth | 190 | 1.0991 | 1.1075 | 1.0793 |
| intermittent | 1410 | 0.7500 | 0.7609 | 0.7440 |

**Conditional & censoring note:** In the aggregate table above, `MAE (during gap)` (`0.71`) is slightly lower than `MAE (no gap)` (`0.79`) due to category volume mix: lower-volume Health & Beauty (`0.62` units/day) has a `26.7%` material-gap rate, whereas higher-volume Dairy & Eggs (`1.94` units/day) has a `3.2%` rate. Within a SKU, phantom stockouts still censor POS sales toward zero and bias naive demand smoothers downward.
