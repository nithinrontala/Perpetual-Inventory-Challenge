# Limitations and evidence required

This repository is a reproducible prototype for the Perpetual Inventory Challenge. Its results are synthetic or assumption-driven. They are not a retailer performance estimate, production count recommendation, or causal ROI result.

## Data and simulator

- The gap model is trained and evaluated on the repository's synthetic inventory simulator. Its theft, receipt errors, spoilage, item metadata, count labels, and event rates are not estimated from retailer operations.
- M5 provides recorded sales, not verified demand, shelf availability, receipts, book on-hand, or count adjustments. Sales forecasting on M5 does not validate inventory-gap predictions.
- Synthetic mapping across categories, aisles, prices, margins, count durations, and dates is illustrative. The M5 category panel does not match the challenge's ten category groupings.
- Count labels are visible only at simulated legacy-policy counts. This missing-not-at-random process limits what count-observed metrics mean.
- The simulator does not capture every operational mechanism or human behavior in a real store. A good synthetic score can reflect simulator design.

## Prediction and evaluation

- The standard-library baseline (`gap_model.py`) is logistic regression for next-day material-gap probability (`0.6363` Oracle AP). The expanded model ladder (`model_ladder.py`) adds Pure-Python GBDT (`0.7405` Oracle AP), a discrete Bayesian HMM state filter (`0.2802` AP), Zeng et al. DLinear (`0.6256` AP), Pure-Python TFT-lite (`0.3186` AP, `0.0231` ECE), multi-horizon (`h=1,7,14`) scoring, and signed-gap GBDT regression (`0.859` units MAE), while demand forecasting (`demand_forecasting.py`) adds Croston, SBA, TSB, ETS, and censoring-aware GBDT. Because `lightgbm` and `pytorch-forecasting` are optional external packages not bundled in stdlib, pure-Python GBDT and TFT-lite serve as lightweight reproducible equivalents rather than full GPU-trained deep networks.
- Oracle metrics use latent synthetic truth and are not available in a store. Count-observed test metrics describe the selected subset and are not representative population estimates; IPW propensity weighting (`0.7177` AP) mitigates but does not eliminate MNAR bias without randomized exploration.
- Brier score, ECE, and EnbPI-style rolling conformal intervals (`79.82%` coverage at `80%` target) are diagnostics on synthetic data, not evidence of real-world calibration. No prospective or causal evaluation has been run.
- The candidate features and time boundaries are designed to avoid target-day and post-count leakage in this prototype, but production data pipelines still need point-in-time lineage and auditing.
- M5 demand analysis evaluates recorded sales only and lacks availability signals for identifying censored demand; censoring-aware GBDT is verified only on the synthetic simulator.

## Count value and optimization

- The core HiGHS/CP-SAT report (`day4_optimizer.md`) uses uniform assumed phantom-gap share (50%), recovery probability (70%), persistence (3.5 days), and placeholder labour rate ($0.35/minute). The extensions (`day4_extensions.md`) add category-specific recovery/persistence priors, ghost-shortage carrying/spoilage mitigation, 3-associate skill rostering, aisle routing, and a 120–360 min/day Pareto frontier; these category priors remain assumed placeholders until measured in operations.
- A sensitivity row or solver run with status `FEASIBLE` (such as CP-SAT at the 30s limit) is not proven optimal. Read its incumbent together with its bound and gap; do not describe it as the optimum.
- Note on the core `day4_optimizer.md` reproduction: OR-Tools CP-SAT and SciPy/HiGHS MILP require installing `requirements-optimization.txt`; in a pure stdlib environment without those optional binaries, `ExactSolverTests` skip and only the greedy/associate/routing extensions run.
- The browser dashboard's What-if tab dynamically re-optimizes a feasible **greedy aisle-bundle heuristic** over `reports/day4_candidates.csv` rather than calling an exact MILP/CP-SAT backend live in the browser.
- Negative synthetic net value under the 3.5-day uniform assumption (`-$15.55`) does not establish that counting is economically harmful in a real store; it demonstrates high sensitivity to persistence and recovery assumptions.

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
