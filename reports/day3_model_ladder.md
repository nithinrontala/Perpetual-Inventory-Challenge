# Module 04: Gap-Prediction Model Ladder & TFT Interpretability

Evaluated on `STORE_0001` (`seed=42`, `skus=1600`, `train_count_labels=16670`, `test_oracle_rows=24000`, `test_count_rows=406`, oracle prevalence=`0.1324`). LightGBM runs when installed; the pure-Python fallback keeps the report reproducible in a standard-library environment.

## Full Model Ladder (Tier 0 Heuristics -> Tier 1 Tabular -> Tier 2 HMM -> Tier 3 DLinear & TFT-lite)

| Tier | Model | Oracle AP | Precision@250 | Lift vs Random | $/risk captured @250 | Brier | 10-bin ECE | Count-obs AP |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 0 · Heuristic | Random | 0.1352 | 0.1333 | 1.01x | $589.60 | n/a | n/a | 0.2195 |
| 0 · Heuristic | ABC priority | 0.0988 | 0.0493 | 0.37x | $122.38 | n/a | n/a | 0.1700 |
| 0 · Heuristic | Low book stock | 0.1386 | 0.1501 | 1.13x | $369.55 | n/a | n/a | 0.2071 |
| 0 · Heuristic | Zero streak / demand | 0.1737 | 0.1931 | 1.46x | $1119.97 | n/a | n/a | 0.2658 |
| 1 · Tabular | Logistic regression (h=1) | 0.6418 | 0.5331 | 4.03x | $3028.90 | 0.0801 | 0.0602 | 0.6032 |
| 1 · Tabular | LightGBM (h=1) | 0.8148 | 0.6669 | 5.04x | $3300.21 | 0.0462 | 0.0167 | 0.8168 |
| 1 · Tabular | GBDT (pure-Python, h=1) | 0.7405 | 0.5949 | 4.49x | $3194.84 | 0.0597 | 0.0404 | 0.7090 |
| 2 · State-Est | Bayesian HMM filter (state-est) | 0.2802 | 0.3405 | 2.57x | $2305.24 | 0.1830 | 0.1751 | 0.3500 |
| 3 · Linear | DLinear check (Zeng et al.) | 0.6256 | 0.5229 | 3.95x | $2997.35 | 0.0775 | 0.0478 | 0.5366 |
| 3 · Attention | TFT-lite (VSN + attention) | 0.3186 | 0.3421 | 2.58x | $2027.37 | 0.1045 | 0.0231 | 0.4465 |

## Multi-horizon comparison (h = 1, 7, 14 days)

| Horizon (days) | Logistic AP | GBDT AP | TFT-lite AP |
|---:|---:|---:|---:|
| 1 | 0.6418 | 0.7405 | 0.3186 |
| 7 | 0.5402 | 0.5961 | 0.2928 |
| 14 | 0.4328 | 0.4607 | 0.2782 |

## Signed-gap regression (E[G] in units) & Unseen-SKU cold-start check

- **LightGBM signed-gap regressor:** MAE=`0.675` units, RMSE=`1.824` units, sign accuracy on non-zero gaps=`81.7%`.
- **Unseen-SKU holdout (10% SKUs withheld from training):** GBDT AP=`0.7991`, TFT-lite AP=`0.3807`.

## ADI/CV² segment breakdown (Oracle AP)

| Segment | Logistic AP | GBDT AP | TFT-lite AP |
|---|---:|---:|---:|
| smooth | 0.4152 | 0.4859 | 0.0897 |
| intermittent | 0.6625 | 0.7591 | 0.3329 |

## TFT-lite variable selection weights by category

| Category | Static (category/ABC/price) | Known future (promo/calendar) | Book stock & days supply | Zero-streak & demand residual | Count age & prior adjustment | Receipts & POS anomalies |
|---|---:|---:|---:|---:|---:|---:|
| Bakery | 0.144 | 0.146 | 0.156 | 0.178 | 0.215 | 0.162 |
| Beverages | 0.218 | 0.100 | 0.188 | 0.133 | 0.190 | 0.171 |
| Dairy & Eggs | 0.163 | 0.125 | 0.152 | 0.128 | 0.268 | 0.163 |
| Fresh Produce | 0.200 | 0.122 | 0.157 | 0.140 | 0.242 | 0.138 |
| Frozen | 0.078 | 0.120 | 0.111 | 0.250 | 0.318 | 0.124 |
| Health & Beauty | 0.458 | 0.062 | 0.052 | 0.144 | 0.211 | 0.074 |
| Household & Cleaning | 0.025 | 0.105 | 0.104 | 0.286 | 0.344 | 0.135 |
| Meat & Seafood | 0.062 | 0.177 | 0.139 | 0.225 | 0.226 | 0.170 |
| Packaged Grocery | 0.166 | 0.125 | 0.147 | 0.196 | 0.194 | 0.172 |
| Snacks & Confectionery | 0.167 | 0.127 | 0.136 | 0.156 | 0.248 | 0.166 |

## TFT-lite temporal attention over 7-day lookback

| Lag (days before prediction) | Attention weight |
|---:|---:|
| t - 1 | 0.1428 |
| t - 2 | 0.1395 |
| t - 3 | 0.1424 |
| t - 4 | 0.1412 |
| t - 5 | 0.1435 |
| t - 6 | 0.1457 |
| t - 7 | 0.1450 |

## Critical Evaluation: DLinear vs Tabular GBDT vs TFT-lite

Per Zeng et al. (2023), a simple linear/tabular model is a formidable baseline on structured inventory features. Where tabular GBDT or Logistic Regression matches or beats TFT-lite on h=1 AP, the extra temporal-attention machinery only pays for itself when known-future promotional calendars and multi-day onset attribution are decision-critical.
