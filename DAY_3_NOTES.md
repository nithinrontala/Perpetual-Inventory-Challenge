# Day 3: gap-risk modelling baseline

## What this implements

The Day 3 command forecasts the next day's material-gap label using only the preceding day's close. It trains a small logistic-regression classifier on earlier labels observed at simulated cycle counts, then scores the final chronological holdout. The comparison methods are random ranking, the simulated ABC schedule, recent sales activity, low book stock relative to demand, and a zero-streak normalized by the demand prior.

The model is deliberately implemented with the Python standard library, so the baseline runs without adding an ML dependency. It uses a fixed feature scaling, L2 penalty, learning rate, and iteration count; this is a first benchmark, not a tuned production model.

## Evaluation boundaries

- The simulator's count-label schedule is selective and based on ABC class. Training and count-observed holdout results therefore inherit missing-not-at-random selection bias.
- The final holdout is scored both on labels observed at counts and on simulator truth for every SKU-day. The latter is an oracle benchmark available only because this is synthetic data.
- The reported precision@k, where k defaults to 250, uses simulator-oracle labels and represents a ranking diagnostic, not realized count value or a deployed plan.
- Brier score and ten-bin expected calibration error are diagnostics. Training labels are selected, the test oracle is synthetic, and no representative real-store calibration set exists.
- Predictors use the day-before target's post-close, pre-count observations and lagged history. They exclude target-day observations, all truth columns, the current count adjustment, and the post-count book balance. A count adjustment is available only as lagged history after that count occurred.
- M5 does not contain on-hand inventory, availability, or ground-truth gaps. It is not a valid source of labels for this classifier.

## Remaining Day 3 work

This checkpoint models only the one-day-ahead horizon; it does not implement a strong LightGBM/CatBoost model, DLinear, TFT, signed-gap regression, a representative calibration procedure, or demand censoring correction. The M5-based gradient-boosting sales baseline and price/calendar feature alignment are also still outstanding from Day 2. Compare these methods only on common chronological folds and be explicit about which results use observed sales versus simulator-only gap truth.

## Reproduce

From the repository root:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.analyze_gaps \
  --output reports/day3_gap_model.md --seed 42 --weeks 104 --skus 1600 \
  --test-days 28 --top-k 250
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

See the generated [Day 3 report](reports/day3_gap_model.md) for the actual metrics. They are tied to the seed, configuration, simulator mechanisms, and evaluation split.
