# Day 3: demand forecasting, gap-risk ladder, and TFT interpretability

## What is implemented

1. **Module 03 Demand Forecasting Ladder** ([src/perpetual_inventory/demand_forecasting.py](src/perpetual_inventory/demand_forecasting.py), [reports/day3_demand_forecasting.md](reports/day3_demand_forecasting.md)):
   - Evaluates Seasonal Naive (lag 7), Trailing-28d Mean, ETS (SES), Croston, Syntetos–Boylan (SBA), TSB, and three Pure-Python GBDT models (naive raw sales, observable censoring-aware, and oracle uncensored) using strictly pre-day `<= t-1` sales and known-future day `t` price/promo/calendar features.
   - Reports MAE, WAPE, MASE, q50/q90 pinball loss, conditional MAE (`no gap` vs `during gap`), and ADI/CV² quadrant breakdown.
   - On `STORE_0001` (`seed=42`), GBDT achieves `MAE 0.7819` (`WAPE 0.7952`, `q90 pinball 0.2039`), outperforming Trailing-28d Mean (`0.7913`), SBA (`0.7914`), Croston (`0.7990`), TSB (`0.8020`), ETS (`0.8149`), and Seasonal Naive (`1.0046`).

2. **Day 3 Baseline & Full Module 04 Model Ladder** ([src/perpetual_inventory/gap_model.py](src/perpetual_inventory/gap_model.py), [src/perpetual_inventory/model_ladder.py](src/perpetual_inventory/model_ladder.py), [reports/day3_gap_model.md](reports/day3_gap_model.md), [reports/day3_model_ladder.md](reports/day3_model_ladder.md)):
   - **Tier 0 Heuristics:** Random (`0.1352` AP), ABC priority (`0.0988`), Low book stock (`0.1386`), Zero-streak/demand (`0.1737`).
   - **Tier 1 Tabular:** Logistic Regression (`0.6418` Oracle AP, `0.5331` P@250) and Pure-Python GBDT (`0.7405` Oracle AP, `0.5949` P@250, `4.49x` lift, `$3,194.84/day` risk captured, `0.0404` ECE, `0.7991` AP on 10% unseen SKUs).
   - **Tier 2 State-Estimation:** Discrete Bayesian HMM filter over `TrueOnHand(i,t)` (`0.2802` Oracle AP, `0.3405` P@250).
   - **Tier 3 Linear vs Attention:** DLinear decomposition check (`0.6256` Oracle AP, `0.5229` P@250) vs Pure-Python TFT-lite (`0.3186` Oracle AP, `0.0231` ECE), plus multi-horizon (`h=1, 7, 14`), signed-gap GBDT (`MAE 0.859` units, `70.4%` sign accuracy), category VSN weights (HBA static share `0.458` vs Household count-age `0.344`), and 7-day temporal attention weights.

## Critical evaluation & boundaries

- Consistent with Zeng et al. (2023), a simple decomposed linear baseline (`DLinear`, `0.6256` AP) outperforms our compact pure-Python attention model (`TFT-lite`, `0.3186` AP), while tabular GBDT (`0.7405` AP) captures the strongest non-linear interactions (`zero_streak × demand × count_age × category`).
- All models train exclusively on historical count-observed MNAR labels (`cycle_count_event == 1`) using pre-count close features; oracle metrics use simulator truth solely for synthetic diagnostics.

## Reproduce

```bash
PYTHONPATH=src python3 -m perpetual_inventory.analyze_demand_forecasting --output reports/day3_demand_forecasting.md --seed 42 --days 730 --skus 1600 --test-days 28
PYTHONPATH=src python3 -m perpetual_inventory.analyze_gaps --output reports/day3_gap_model.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
PYTHONPATH=src python3 -m perpetual_inventory.analyze_model_ladder --output reports/day3_model_ladder.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
```
