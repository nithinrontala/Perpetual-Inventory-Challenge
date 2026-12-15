# Simulator demand-censoring diagnostic

This is a controlled synthetic experiment. It is not M5 evidence or a real-store demand estimate. The simulator constructs true demand and availability, so its uncensored flag is an oracle unavailable in M5.

| Category | SKUs | Days | Mean true demand | Observed zero fraction | Censored fraction | Material-gap fraction |
|---|---:|---:|---:|---:|---:|---:|
| Bakery | 70 | 50960 | 1.1159 | 0.3469 | 0.0140 | 0.0492 |
| Beverages | 180 | 131040 | 0.9822 | 0.3939 | 0.0113 | 0.1209 |
| Dairy & Eggs | 90 | 65520 | 1.8227 | 0.1909 | 0.0211 | 0.0226 |
| Fresh Produce | 120 | 87360 | 1.3223 | 0.2919 | 0.0166 | 0.0384 |
| Frozen | 150 | 109200 | 0.6058 | 0.5542 | 0.0059 | 0.0584 |
| Health & Beauty | 180 | 131040 | 0.5927 | 0.5649 | 0.0067 | 0.1559 |
| Household & Cleaning | 140 | 101920 | 0.5044 | 0.6115 | 0.0040 | 0.0547 |
| Meat & Seafood | 110 | 80080 | 0.8167 | 0.4589 | 0.0098 | 0.0699 |
| Packaged Grocery | 400 | 291200 | 0.8912 | 0.4286 | 0.0101 | 0.0419 |
| Snacks & Confectionery | 160 | 116480 | 1.1936 | 0.3261 | 0.0148 | 0.0578 |

Overall censoring fraction: 0.0107; overall material-gap fraction: 0.0688.

## Rolling holdout (constant-mean diagnostic)

Train days: 700; test days: 28; SKUs: 1600; overall censored fraction: 0.0107.

| Training target | MAE on true test demand | WAPE on true test demand | Test points |
|---|---:|---:|---:|
| All observed POS sales | 0.7540 | 0.8128 | 44800 |
| Only truly uncensored training days (oracle) | 0.7546 | 0.8134 | 44800 |

The second row is an oracle-mask comparison, not a deployable method: it uses simulator-only knowledge of whether demand was censored. It shows the direction and possible size of censoring bias under this simulator only. M5 has no such availability mask. The constant-mean forecast is a diagnostic, not the required gradient-boosting baseline.
