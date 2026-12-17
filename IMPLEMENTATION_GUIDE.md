# Perpetual Inventory Challenge: Implementation Guide

## How I would approach it

I would treat this as a **decision system**, not a model-building contest:

> Given a limited amount of store labour, which SKU-location should be counted, when, and by whom, to recover the most defensible economic value?

The pipeline is:

`demand + inventory events → hidden true stock → observed signals → gap risk/value → feasible count plan → measurable outcomes`

The strongest submission is a small, reproducible end-to-end system with honest baselines and a defensible objective. I would not start by building a transformer or a polished app. The challenge weights problem formulation highest, and the optimiser must turn predictions into an executable plan.

## Decisions to make on day one

Write these decisions in `PROBLEM.md` before implementing models. Treat the values below as initial choices to validate, not facts about retail.

1. **Unit of analysis:** one store, one SKU, one day. Use the assignment's roughly 1,600 SKUs and 730 daily observations (104 weeks is 728 days).
2. **Gap convention:** `G = book_on_hand - true_on_hand`. Positive gaps are phantom stock; negative gaps are ghost shortages.
3. **Primary prediction:** calibrated probability of a material, count-actionable gap at each forecast horizon, paired with a conditional signed gap-magnitude estimate. Define the material threshold in units and dollars. This is more useful to the count decision than raw discrepancy classification alone.
4. **Decision objective:** expected net value of counting, in dollars. Include probability, gap magnitude, recovery likelihood, remaining impact duration, lost sales/margin (and relevant overstock effects), count labour, and aisle setup. Avoid counting labour cost twice: either subtract it in the item value or in the optimiser objective, not both.
5. **Evaluation boundary:** simulator truth is available for controlled offline evaluation, but the model must only see observable features and labels available at historical count events. Report simulator-oracle results separately from count-observed results.
6. **Primary plan:** rolling seven-day plan, 240 usable labour minutes per day, three associates, category-dependent count time, four minutes of setup per aisle visited per day, and the 90-day compliance floor.
7. **Scope guard:** implement the one-store system. For 2,000 stores, provide arithmetic, architecture, costs, and rollout design; do not pretend to have built a chain-scale production service.

Keep an assumptions register alongside these choices. Mark each assumption as measured, sourced, or deliberately simplified, and show sensitivity for the assumptions that dominate plan value.

## Implementation sequence

### 1. Create a reproducible project skeleton

Use the language and tools you already work fastest in. A practical default is Python, Parquet, pandas or Polars, scikit-learn/LightGBM, OR-Tools CP-SAT, and Streamlit. Pin dependencies and make the complete demo start with one documented command.

Suggested layout:

```text
README.md
PROBLEM.md
LIMITATIONS.md
AI_USAGE.md
data_dictionary.md
configs/
src/
  data/          # demand panel, inventory simulator, labels
  features/      # point-in-time features
  models/        # heuristics, baselines, candidate models
  value/         # expected count value
  optimize/      # greedy, CP-SAT, MILP
  evaluation/    # backtests, metrics, plots
app/             # reviewer-facing application
tests/
```

Start with a fixed seed, a small development slice, and a single end-to-end command. Add a larger run only after the pipeline works. Keep generated data and model outputs out of source control unless they are small demo fixtures.

**Checkpoint:** a clean environment can generate a tiny panel, run one baseline and one plan, and reproduce the same results.

### 2. State the business problem and value tree

In `PROBLEM.md`, define sets, indices, observable variables, latent variables, parameters, predictions, and decisions. Keep prediction separate from action. Draw the path from an inventory gap to customer and P&L effects; put a value or explicit assumption on every edge.

Include both signs of the gap and distinguish:

- phantom stock that suppresses replenishment and can cause an unknown shelf out-of-stock;
- ghost shortage that can cause over-ordering, carrying cost, spoilage, or markdown;
- misplaced stock, where the record may be accurate but the item is not available to the shopper.

Give the business objective in currency, plus a model/decision/business metric hierarchy. State the counterfactual limitation: an offline prediction score does not prove that the count plan caused incremental sales. Reserve causal claims for a designed field experiment.

**Checkpoint:** a reviewer can tell what the model predicts, what the optimiser chooses, what one unit of value means, and which assumptions could invalidate the ROI.

### 3. Build demand and a seeded inventory simulator

Use M5 as the demand backbone if accessible, as the assignment recommends. Select one store and a manageable SKU subset, then map items into the challenge's ten category-like groups as **simulated metadata**; do not present that mapping as ground truth. Use a contiguous 730-day window (the `--days` option preserves the assignment's exact row count; `--weeks 104` would produce 728) and document any mismatch between public data and the assignment scope.

Maintain separate state for:

- true physical on-hand;
- book on-hand, updated by recorded events;
- observed sales, censored by true availability;
- receipts, promotions, prices, calendar/weather context, and count events.

Introduce configurable, seeded mechanisms from the brief: theft (bursty multi-unit events), receiving/case-pack errors, mis-scans, unrecorded spoilage/damage, misplaced stock, return/transfer errors, and off-system DSD receipts. Simulate legacy ABC-driven count selection so count labels are missing-not-at-random. Do not feed simulator-only truth or future events into model features.

Validate the simulator before fitting models:

- demand intermittency and category patterns are plausible against the source panel;
- gaps have the intended signs, zero inflation, and heavy tails;
- configurable event rates and record-inaccuracy levels are documented and justified;
- disabling a mechanism changes the expected downstream signals;
- rerunning the same seed reproduces the same data.

**Checkpoint:** one command writes a documented, deterministic panel with both observable columns and isolated ground truth.

### 4. Establish leakage-safe baselines

Use chronological train/validation/test splits and rolling-origin backtests. Every feature at time `t` must use only information available at `t`. Keep a feature-availability audit.

Build the smallest meaningful model ladder:

1. Random, fixed ABC rotation, and simple zero-streak / high-activity / low-book-stock heuristics.
2. Logistic regression and a well-tuned LightGBM or CatBoost.
3. DLinear/NLinear as the required simple temporal check.
4. One TFT implementation using a maintained library, after the above work.

For demand forecasting, include seasonal-naive and a strong gradient-boosting baseline; explicitly compare naïve raw-sales training with a censoring-aware approach. Produce quantiles for downstream uncertainty. Do not spend the schedule implementing a zoo of architectures or a TFT from scratch.

Report precision@250 (or the actual daily feasible count capacity), PR-AUC, calibration, lift over the strongest heuristic, and dollars-at-risk captured. Segment by category and demand intermittency (ADI/CV²). Show results both on counted labels and on a held-out simulator-truth set so selection bias is not hidden.

**Checkpoint:** a reproducible leaderboard identifies whether added model complexity improves the decision-relevant metrics, not just a generic score.

### 5. Turn predictions into count value

For each SKU/day, compute an auditable expected net count value. Start with the assignment's structure:

`gap risk × conditional gap magnitude × recovery probability × remaining impact × daily lost units × margin`

Then account for ghost-shortage benefits where relevant, false-positive/opportunity costs, and labour cost exactly once. Make recovery probability and remaining impact duration category-aware where evidence supports it; otherwise expose them as assumptions and vary them in sensitivity analysis.

Implement a transparent top-value baseline and a greedy marginal-value baseline that respects aisle setup. Check whether the assumed diminishing-returns/submodularity property actually holds before claiming a guarantee.

**Checkpoint:** every planned count can be explained with its risk, estimated value, time, and assumptions.

### 6. Formulate and benchmark the count plan

Represent SKU `i`, aisle `a`, day `d`, and associate `w`. The main decision is whether to count an item; link it to aisle visits and, where modeled, an eligible associate.

The model must account for:

- no duplicate count of a SKU within the seven-day horizon;
- count minutes plus aisle setup minutes against daily capacity;
- 240 usable minutes per day across available associates;
- four setup minutes once per aisle visited per day;
- required counts for items approaching or past the 90-day compliance limit;
- skills or category coverage if the data supports those constraints.

Start with the simplest feasible model and add extensions only when they are testable. Avoid making every constraint hard if that can make the model infeasible; report softened constraints and penalties. Use OR-Tools CP-SAT as the primary model, scale dollar objectives to integer cents, set a time limit, warm-start from greedy, and report both incumbent objective and best bound. Build the MILP comparison on the same core formulation where practical; document any differences rather than comparing unlike problems.

Benchmark random, ABC, heuristic, top-k probability, top-k expected value, greedy, and the solver. Report net value per labour hour, capacity use, compliance, solve time, and optimality gap. Include an aisle-clustering visualization and inspect cases where an apparently low-value aisle bundle beats a high-value isolated item.

**Checkpoint:** the seven-day plan is feasible, reproducible, auditable, and better than simple baselines on the stated objective.

### 7. Close the loop and make a reviewer-facing app

Build the app around precomputed, versioned experiment outputs first. Make the plan concrete: SKU, aisle, day, associate (if assigned), minutes, gap probability, estimated value, and reason. Add a what-if view that changes labour minutes, recovery rate, threshold, or labour cost and recomputes the plan or clearly labels any approximation.

Cover the requested story: problem/value tree, data and simulator, statistical findings, forecasting, gap-model leaderboard, optimisation and count plan, what-if, scale, and results/limitations. Keep it fast to start and include a visible limitations panel.

The model's own counts generate future labels, so plan for feedback bias: log selection probabilities, preserve compliance/random exploration counts, and monitor outcome coverage. In the scale document, describe shadow mode, a small canary, go/no-go metrics, fallback to greedy, and how store-manager overrides are recorded.

**Checkpoint:** a reviewer can launch the app quickly, inspect the real plan, compare baselines, and change an assumption without mistaking synthetic outputs for production evidence.

## Five-day execution plan

| Day | Main work | End-of-day evidence |
|---|---|---|
| 1 | Formulation, value tree, data schema, seeded simulator | `PROBLEM.md`, data dictionary, reproducible sample data |
| 2 | Simulator checks, EDA, demand/heuristic/LightGBM baselines | Baseline metrics and leakage-safe split |
| 3 | Gap model ladder, DLinear check, TFT if baselines are stable | Calibration and decision-metric leaderboard |
| 4 | Count-value model, greedy, CP-SAT, MILP comparison | Feasible seven-day plan and benchmark table |
| 5 | Scale design, app, limitations, AI usage, deck, clean run | Submission checklist passes from a fresh setup |

This is a time-box, not a reason to fake completeness. If behind, cut optional model tiers, extensive hyperparameter tuning, and app polish before cutting the formulation, simulator validation, honest baselines, or optimiser. The challenge itself says to protect Modules 00 and 06.

### Day 1 checkpoint

The initial Day 1 foundation is in place: [PROBLEM.md](./PROBLEM.md) defines the prediction target, decision, economics, assumptions, and evaluation limits; [data_dictionary.md](./data_dictionary.md) documents the separated observed/truth schema; and a seeded, configurable, streaming simulator plus focused tests generate a small demo. The default uses synthetic demand; an optional M5-backed mode uses a pre-simulation prior and an observed-sales proxy, not verified uncensored demand. The simulator includes simplified return, transfer, e-commerce, compound-theft, forced-zero, and regime mechanisms. Their rates and outputs still need full-horizon calibration and must not be presented as retailer estimates.

### Day 2 checkpoint

The M5 import path and standard-library sales EDA/rolling one-step baseline are implemented. An optional M5-backed simulator mode derives priors from a pre-simulation window and uses subsequent observed sales as a demand-path proxy, with source-date provenance and no lookahead into the simulated horizon. The raw dataset remains untracked. [DAY_2_NOTES.md](./DAY_2_NOTES.md) records measured sales EDA and separates sales forecasts from latent demand. The 730-day simulator diagnostic in [reports/day2_simulation.md](./reports/day2_simulation.md) reports a 9.25% material-gap rate after adding the assignment's event and regime mechanisms; this exceeds the rough 3–8% reference and requires further calibration. Calendar/price features and the required strong LightGBM baseline remain follow-up work, as does a deployable censor-aware model.

### Day 3 checkpoint

The initial one-day-ahead gap-risk baseline is implemented in [src/perpetual_inventory/gap_model.py](./src/perpetual_inventory/gap_model.py). It trains a standard-library logistic classifier on earlier count-observed simulator labels, compares it with simple ranking heuristics, and evaluates the later holdout separately on count-observed labels and full simulator truth. Predictors use only information through the previous day's close and exclude target-day count adjustments, post-count book balances, and all truth-only fields. [DAY_3_NOTES.md](./DAY_3_NOTES.md) explains the MNAR and synthetic-evaluation limits; [reports/day3_gap_model.md](./reports/day3_gap_model.md) contains the reproducible run's metrics. M5 cannot validate inventory-gap predictions because it has no gap or availability labels. LightGBM/CatBoost, DLinear, TFT, signed-gap estimation, representative calibration, and the M5 price/calendar sales model remain unimplemented.

### Day 4 checkpoint

The initial value model and seven-day planner are implemented in [src/perpetual_inventory/value_model.py](./src/perpetual_inventory/value_model.py) and [src/perpetual_inventory/count_optimizer.py](./src/perpetual_inventory/count_optimizer.py). They compare a no-action reference and compliance-only plan with random, ABC, probability-ranked, net-value-ranked, marginal-greedy, CP-SAT, and HiGHS MILP plans under shared capacity, aisle setup, no-repeat, and compliance constraints. The gross-value assumptions and missing associate-level scheduling are documented in [DAY_4_NOTES.md](./DAY_4_NOTES.md); the generated plan and solver comparison are in [reports/day4_optimizer.md](./reports/day4_optimizer.md) and [reports/day4_count_plan.csv](./reports/day4_count_plan.csv). This is synthetic and assumption-driven, not measured ROI. The greedy method has no submodular guarantee.

### Day 5 checkpoint

A local reviewer dashboard is available at [app/index.html](./app/index.html). It reads the generated Day 3/Day 4 reports and selected plan, presents the separate oracle and count-observed cohorts, and includes a what-if **revaluation** of the fixed selected schedule (it does not re-optimize). The submission handoff includes [LIMITATIONS.md](./LIMITATIONS.md), [AI_USAGE.md](./AI_USAGE.md), [SCALE_AND_ROLLOUT.md](./SCALE_AND_ROLLOUT.md), and the keyboard-navigable [PRESENTATION.html](./PRESENTATION.html). [README.md](./README.md) includes the reproduction and local dashboard commands.

This closes the initial five-day prototype workflow, not the evidence gaps: there is no real inventory-gap dataset, representative calibration, signed-gap value model, associate-level schedule, production service, or causal field result. Scale and cost numbers remain unbenchmarked planning estimates. Do not present synthetic performance or assumed dollars as retailer outcomes.

## Tests and acceptance checks

- **Simulator:** same seed gives same output; inventory state transitions balance; impossible negative true stock is handled explicitly; disabling a mechanism removes its effect.
- **Features and labels:** no future data; no simulator truth leaks into predictors; only counted events create observed labels; split boundaries are respected.
- **Metrics:** precision@k uses the actual feasible `k`; ranking ties are deterministic; all baselines use the same test period and label definition; calibration is measured before and after calibration.
- **Value:** units are consistent; costs are subtracted once; zero risk yields no positive risk value; sensitivity outputs identify assumptions driving the result.
- **Optimiser:** selected items obey capacity, setup, assignment, no-repeat, and compliance rules; infeasibility is explicit; a tiny hand-checkable instance matches brute force; a time-limited solve reports its bound/gap.
- **Application:** fresh-start command works; missing outputs produce a clear error; charts and tables are based on saved run artifacts, not invented placeholder metrics.

## Interview preparation: understand, do not memorize

Be ready to derive and defend:

- why an associate can count a flagged SKU and find the record correct without proving the model was wrong (measurement, latent state, and threshold uncertainty);
- why three days of zero sales with positive book stock has multiple explanations, and what extra signal would distinguish them;
- how aisle setup changes the optimal plan and why a small item bundle can beat an isolated high-value count;
- what precision@250 means relative to random, heuristic, and economic break-even baselines;
- where the value tree is most fragile and how changing recovery or persistence assumptions changes the plan;
- why simulator-truth performance differs from performance on MNAR count labels;
- why a TFT improvement is or is not worth its inference cost, especially if DLinear or LightGBM is competitive;
- how 2,000 stores change feature serving, optimisation, central labour allocation, monitoring, exploration, and rollout.

Keep a short experiment log with the hypothesis, change, result, and decision. Include one example of AI-generated work you rejected and why in `AI_USAGE.md`; only claim results and citations you personally checked.

## Final deliverables checklist

- [x] Reproducible README commands; local raw M5 data remains ignored
- [x] `PROBLEM.md` with formal target, objective, value tree, assumptions, and counterfactual
- [x] Seeded simulator, config, tests, and `data_dictionary.md`
- [ ] Strong, calibrated leakage-safe model ladder and demand baselines; current models are initial baselines only
- [ ] Representative calibrated risk/value outputs; current sensitivity analysis uses explicit placeholder assumptions
- [x] Greedy, CP-SAT, and MILP comparison against random, ABC, probability, and net-value heuristics
- [x] Concrete feasible seven-day simulated count plan
- [x] Scale design with explicit unbenchmarked capacity/cost assumptions, feedback-bias mitigation, and rollout gates
- [x] Local reviewer dashboard, `LIMITATIONS.md`, `AI_USAGE.md`, and concise presentation deck
- [ ] Real inventory/count data, associate-level schedule, production deployment, and controlled field evidence
