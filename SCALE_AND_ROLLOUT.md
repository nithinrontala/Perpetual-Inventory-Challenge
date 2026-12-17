# Scale design and rollout

## Current boundary

The prototype represents one simulated store and 1,600 SKUs. The current model, cost assumptions, data, and plan are not validated for a retailer. This document describes a possible 2,000-store operating design and the arithmetic to test it; it is not a production architecture or vendor quote.

## Target workflow

1. **Store data ingestion:** receive versioned daily sales, receipts, adjustments, counts, item/location metadata, and availability signals. Validate completeness, timestamps, units, and store identity before scoring.
2. **Point-in-time features:** construct features from the store's close-of-day state. Keep target-day counts and post-count adjustments out of pre-count features. Record source watermarks and a feature-schema version.
3. **Batch scoring:** run a versioned model by store and SKU. Write probabilities, signed-gap estimates when validated, model version, feature timestamp, and uncertainty.
4. **Per-store planning:** solve a separate seven-day plan per store, enforcing its actual daily associate availability, count durations, setup, compliance, category coverage, and no-repeat rules. Save solver status, objective, bound, gap, inputs, and fallback reason.
5. **Human review and execution:** show the plan to a manager, allow explicit overrides, and record accepted/rejected items and reasons. A feasible greedy plan is the fallback when the exact solver fails or times out.
6. **Outcome logging:** record count-selection probabilities, counts performed, signed adjustments, and downstream outcomes. Keep required compliance counts and a randomized exploration sample so labels do not become fully determined by the model.
7. **Monitoring:** monitor data freshness, score/feature drift, label coverage by category and risk band, calibration on representative labels, feasibility, manager overrides, count adherence, service guardrails, and solver status.

Use idempotent store/date/model-version keys. Store the input snapshot or stable references to it so the plan can be reproduced. Restrict store-level inventory and employee data by role, encrypt it in transit and at rest, and define retention before production use.

## Capacity and compute estimates

### Input volume

The single-store prototype uses about 1,600 SKUs. The assignment's chain-scale example is 2,000 stores with 40,000 SKU-locations per store:

`2,000 × 40,000 = 80,000,000 SKU-store rows/day`

At 14 forecast horizons, this is up to 1.12 billion SKU-store-horizon outputs per day:

`80,000,000 × 14 = 1,120,000,000 predictions/day`

For an illustrative 32 numeric features stored as 8-byte values, raw feature values alone are 20.48 GB/day (decimal), before identifiers, indexes, serialization, replication, or historical retention:

`80,000,000 × 32 × 8 bytes = 20,480,000,000 bytes/day`

Storing 14 float32 predictions per SKU-store row adds 4.48 GB/day before metadata or compression. These are arithmetic estimates; actual feature count, data formats, inference shape, and retention are not yet specified.

### Initial performance budget (to benchmark)

Assume, only for initial sizing, that a single scoring worker sustains 500 SKU-store rows/second and one optimizer thread is used per store:

| Work | Planning assumption | Arithmetic target | Status |
|---|---:|---:|---|
| Daily feature scoring | 500 rows/second per worker; 90 workers | 80M / 45K rows/s ≈ 1,778 seconds (29.6 minutes) ideal wall time | Unbenchmarked capacity estimate; excludes data I/O and queueing |
| Scoring CPU | Same single-pass throughput | 80M / 500 rows/s = 44.4 vCPU-hours | If each worker uses one vCPU; multi-horizon model cost must be benchmarked |
| One store optimizer run | 30-second wall-time limit; one solver thread | 2,000 × 30 sec = 16.7 vCPU-hours worst case | Does not include multi-threaded solver CPU or orchestration |
| Nightly score-and-plan batch | 90 scoring workers plus parallel store optimization | Target completion under 30 minutes after all store feeds close | Proposed SLO; validate with representative load and tail latency |
| Manager what-if response | Cached features and warm process | Target p95 under 3 seconds per store | Proposed UX target; not measured |

If the model emits all 14 horizons in one multi-output pass, use the row-scoring estimate as a starting point. If it requires 14 independent scoring passes, scoring CPU and wall-time demand can approach 14 times that estimate. Benchmark the actual model and feature pipeline rather than assuming either case.

At an **illustrative, not quoted** compute rate of `$0.05 per vCPU-hour`, this single-pass sizing implies about `$2.22/day` for scoring and up to `$0.83/day` for one-thread optimizer work per store, or roughly `$3.05/day` combined. Fourteen separate inference passes could raise the scoring portion to about `$31.11/day` under the same linear assumption. These figures exclude storage, network, orchestration, redundancy, observability, development, support, solver parallelism, and data-processing costs. Replace the rate with a chosen provider's current quote and throughput with load-test results before budgeting.

Partition feature and result artifacts by store/date and model version. Keep online serving out of scope initially: a daily batch and cached plan are simpler and auditable. If store feeds arrive late, mark that store stale and fall back to its documented policy rather than silently scoring partial data. Establish a separate latency budget for urgent events such as a late truck receipt; do not imply that a nightly plan reacts to intraday changes.

Instrument operational failure modes explicitly:

- **Alert fatigue and distrust:** monitor recommendation acceptance, completion, and override rates by store/category; sample feedback with operations and avoid increasing list volume to compensate for low adoption.
- **Gaming or false completion:** reconcile planned assignments with count timestamps, posted adjustments, and audit samples; treat a completion flag alone as insufficient evidence.
- **Manager overrides:** record the item, original score/value, override action, reason, actor role, and model version. Review patterns with store operations and do not silently feed overrides back as labels.
- **Late or broken data / solver failures:** surface the affected store, source watermark, solver status, and fallback used; retain the last safe policy instead of presenting a partial or infeasible plan as success.

## Modeling and optimization at chain scale

- Start with a global model and compare it with store/region/category calibration or lightweight cluster-specific heads. Candidate store clusters include format, region, demographics, shrink profile, and replenishment process. Avoid a separate high-variance model per sparse store without evidence.
- Define cold-start behavior for new stores, new SKUs, remodels, and planogram resets: metadata/category priors, a safe heuristic, and exploration counts until usable labels accumulate.
- Train on richly instrumented stores only if transfer to sparse-label stores is tested. Compare full retraining with incremental updates; record the compute and label requirements of each. If TFT is selected, benchmark distilling it to a smaller model and compare decision value—not only predictive metrics—against the inference savings.
- Treat 2,000 store plans as parallel subproblems only when labour budgets are independently fixed. If a central pool reallocates labour, formulate a master allocation problem over stores and use marginal-value curves from per-store subproblems (for example, Lagrangian relaxation) to allocate hours. The total central budget and store-specific labour availability must be supplied before this can be solved.
- Set per-store solve SLAs, cache feasible plans, warm-start from a verified heuristic where supported, and persist the incumbent, bound, gap, model version, and fallback reason.

The prototype has no measured throughput, cold-start evaluation, central labour allocation, or production feature store. These are design requirements and experiment questions, not implemented services.

## Feedback bias and measurement

If the model determines which items get counted, it also determines which labels become visible. Preserve a safe randomized exploration sample and compliance counts; log each eligible item's selection probability and the decision version. Use propensity-aware or randomized evaluation only after the logging contract is verified. Do not treat uncounted items as negative labels.

As an initial experiment setting, reserve **5% of the 240-minute daily budget (12 minutes per store-day)** for randomized eligible items outside compliance requirements. This is a proposed starting point, not an optimal exploration rate; aisle setup means it does not translate to a fixed number of counts. Track propensity, category coverage, label yield, and displaced expected value, then adjust the rate using measured learning benefit and a pre-specified service guardrail.

Before claiming incremental value, run a pre-registered controlled field test. Keep compliance behavior in both arms, define store/aisle cluster boundaries to reduce interference, measure adherence, and choose a customer/service guardrail. Track signed count adjustments, item availability, sales, waste/markdown, and labour. Prediction metrics alone are not a go decision.

## Staged rollout and gates

### 1. Offline validation

- Replace synthetic labels with audited count/availability data.
- Establish point-in-time feature tests and representative temporal holdouts.
- Measure signed-gap error, calibration, category/intermittency slices, and economics using sourced inputs.
- Verify a hand-solvable optimizer case, infeasibility reporting, and hard capacity/compliance behavior.

### 2. Shadow mode

- Run on all eligible feeds without changing store work.
- Require complete inputs, reproducible scores, feasible plans, transparent solver bounds/status, and auditable model/data versions.
- Compare recommendations with current policy and have operations review samples.
- Stop or fall back on stale data, schema drift, infeasibility, or unexplained score shifts.

### 3. Small controlled canary

- Select a limited number of comparable stores and pre-register the randomization unit and analysis.
- Keep required counts and randomized exploration in both groups.
- Record overrides and adherence; evaluate incremental outcomes with confidence intervals and service guardrails.
- No expansion if data coverage, feasibility, service, or safety guardrails fail.

### 4. Gradual expansion

Expand in measured cohorts only after the experiment supports positive net value and stable service outcomes. Keep rollback, the existing count policy, and a tested greedy fallback available. Re-estimate operating costs and retrain/monitor by season and category.

## Go / no-go checklist

- [ ] Data contracts, point-in-time availability, and count-label provenance are audited.
- [ ] Representative labels support calibration and signed-gap value estimates.
- [ ] All store plans meet actual staff availability, compliance, and setup constraints.
- [ ] Timeouts, infeasibility, stale data, and overrides have explicit safe handling.
- [ ] Exploration and selection-probability logging are operating.
- [ ] A controlled test shows decision value without breaching customer/service guardrails.
- [ ] The chosen infrastructure has passed a 2,000-store load test and current-cost review.
