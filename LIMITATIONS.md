# Limitations and evidence required

This repository is a reproducible prototype for the Perpetual Inventory Challenge. Its results are synthetic or assumption-driven. They are not a retailer performance estimate, production count recommendation, or causal ROI result.

## Data and simulator

- The gap model is trained and evaluated on the repository's synthetic inventory simulator. Its theft, receipt errors, spoilage, item metadata, count labels, and event rates are not estimated from retailer operations.
- M5 provides recorded sales, not verified demand, shelf availability, receipts, book on-hand, or count adjustments. Sales forecasting on M5 does not validate inventory-gap predictions.
- Synthetic mapping across categories, aisles, prices, margins, count durations, and dates is illustrative. The M5 category panel does not match the challenge's ten category groupings.
- Count labels are visible only at simulated legacy-policy counts. This missing-not-at-random process limits what count-observed metrics mean.
- The simulator does not capture every operational mechanism or human behavior in a real store. A good synthetic score can reflect simulator design.

## Prediction and evaluation

- The implemented model is a standard-library logistic-regression baseline for next-day material-gap probability. It does not implement the full 1–14 day target, a conditional signed-gap magnitude model, LightGBM/CatBoost, DLinear, or TFT.
- Oracle metrics use latent synthetic truth and are not available in a store. Count-observed test metrics describe the selected subset and are not representative population estimates.
- Brier score and expected calibration error are diagnostics on synthetic data, not evidence of real-world calibration. No prospective or causal evaluation has been run.
- The candidate features and time boundaries are designed to avoid target-day and post-count leakage in this prototype, but production data pipelines still need point-in-time lineage and auditing.
- The demand analysis evaluates recorded sales and lacks availability signals for identifying censored demand.

## Count value and optimization

- The base value model uses assumed phantom-gap share (50%), recovery probability (70%), persistence (3.5 days), and placeholder labour rate ($0.35/minute). Sensitivity demonstrates that the plan is highly dependent on these assumptions.
- Signed gap, conditional gap magnitude, ghost-shortage benefits, category-specific recovery, true remaining impact, and verified lost margin are not modeled.
- A single next-day risk probability is held constant across the seven-day horizon. Future receipts, promotions, replenishment, demand changes, and count treatment effects are not forecast.
- The plan enforces aggregate 240-minute daily capacity, setup time, no repeat counts, and a 90-day compliance floor. It does not assign named associates or model staff availability, skills, travel routing, or store-specific schedules.
- A sensitivity row with solver status `FEASIBLE` is not proven optimal. Read its incumbent together with its bound and gap; do not describe it as the optimum.
- The browser dashboard's what-if controls revalue the already-selected plan only. They do not rerank items or rerun an optimizer.
- The objective uses item labor and aisle setup labor once, but omits important value-tree effects. Negative synthetic net value does not establish that counting is economically harmful in a real store.

## Product and operational readiness

- The dashboard is a local, static reviewer interface reading generated Markdown reports and a CSV. It is not authenticated, multi-tenant, hosted, or connected to live inventory.
- The seven-day artifact is simulated and has no associate assignment. Do not dispatch it to store staff.
- No real-world A/B test, incremental sales analysis, service-level guardrail, production load test, security review, or deployment has been completed.
- Scale-throughput, latency, and compute-cost numbers in [SCALE_AND_ROLLOUT.md](SCALE_AND_ROLLOUT.md) are explicit planning assumptions, not benchmark results or vendor quotes.

## Evidence needed next

1. Obtain governed store-level inventory snapshots, counts, sales, receipts, availability, replenishment, price/margin, and labour data with clear timestamps and privacy controls.
2. Audit historical count selection and preserve randomized exploration so labels are not restricted to the existing policy.
3. Validate temporal features, fit signed-gap and calibrated risk models on representative data, and compare to strong simple baselines.
4. Source or estimate recovery, persistence, margins, and count cost; include both phantom and ghost-shortage consequences without double counting.
5. Extend planning to actual associate schedules and validate solver feasibility and fallback behavior.
6. Run shadow mode, then a pre-registered controlled field experiment with adherence and customer/service guardrails before claiming incremental value.
