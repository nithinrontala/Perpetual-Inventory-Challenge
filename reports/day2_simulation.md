# Simulator demand-censoring diagnostic

This is a controlled synthetic experiment. It is not M5 evidence or a real-store demand estimate. The simulator constructs true demand and availability, so its uncensored flag is an oracle unavailable in M5.

| Category | SKUs | Days | Mean true demand | Observed zero fraction | Censored fraction | Material-gap fraction |
|---|---:|---:|---:|---:|---:|---:|
| Bakery | 70 | 51100 | 1.1773 | 0.3359 | 0.0196 | 0.0453 |
| Beverages | 180 | 131400 | 1.0437 | 0.3762 | 0.0162 | 0.1270 |
| Dairy & Eggs | 90 | 65700 | 1.9405 | 0.1866 | 0.0325 | 0.0321 |
| Fresh Produce | 120 | 87600 | 1.3940 | 0.2809 | 0.0241 | 0.0467 |
| Frozen | 150 | 109500 | 0.6411 | 0.5417 | 0.0088 | 0.0817 |
| Health & Beauty | 180 | 131400 | 0.6236 | 0.5544 | 0.0119 | 0.2673 |
| Household & Cleaning | 140 | 102200 | 0.5366 | 0.5973 | 0.0066 | 0.0729 |
| Meat & Seafood | 110 | 80300 | 0.8657 | 0.4434 | 0.0130 | 0.0765 |
| Packaged Grocery | 400 | 292000 | 0.9408 | 0.4149 | 0.0148 | 0.0568 |
| Snacks & Confectionery | 160 | 116800 | 1.2688 | 0.3126 | 0.0230 | 0.0735 |

Overall censoring fraction: 0.0159; overall material-gap fraction: 0.0925.

## Rolling holdout (constant-mean diagnostic)

Train days: 702; test days: 28; SKUs: 1600; overall censored fraction: 0.0159.

| Training target | MAE on true test demand | WAPE on true test demand | Test points |
|---|---:|---:|---:|
| All observed POS sales | 0.7809 | 0.7941 | 44800 |
| Only truly uncensored training days (oracle) | 0.7817 | 0.7950 | 44800 |

The second row is an oracle-mask comparison, not a deployable method: it uses simulator-only knowledge of whether demand was censored. It shows the direction and possible size of censoring bias under this simulator only. M5 has no such availability mask. The constant-mean forecast is a diagnostic, not the required gradient-boosting baseline.

## Mechanism ablations (simulator truth)

Disabling individual error streams confirms each generative mechanism contributes directly to downstream censoring and gap prevalence.

| Scenario | Censored fraction | Material-gap fraction | Phantom (G>0) | Ghost (G<0) | Mean |G| |
|---|---:|---:|---:|---:|---:|
| Baseline (all mechanisms) | 0.0159 | 0.0925 | 0.1285 | 0.0732 | 0.7951 |
| No theft (theft_rate_multiplier=0) | 0.0148 | 0.0647 | 0.0984 | 0.0764 | 0.6211 |
| No misplaced stock | 0.0143 | 0.0929 | 0.1273 | 0.0719 | 0.8304 |
| No spoilage | 0.0158 | 0.0875 | 0.1120 | 0.0725 | 0.7622 |
| No receiving / DSD / scan errors | 0.0159 | 0.0405 | 0.0887 | 0.0308 | 0.2649 |
| No regime shifts (days 400 & 550 off) | 0.0156 | 0.0780 | 0.1168 | 0.0690 | 0.6628 |
