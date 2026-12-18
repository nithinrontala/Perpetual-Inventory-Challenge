# Perpetual Inventory Challenge

A reproducible, single-store prototype for the perpetual inventory challenge: formal problem definition, seeded inventory simulator, M5 sales analysis, gap-risk baseline, count-value assumptions, seven-day optimizer, and local reviewer dashboard. Gap-model results are synthetic evidence only; financial estimates are assumption-driven, not retailer performance or ROI evidence.

## Quick start (two commands, under two minutes)

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m http.server 8000
```

Then open [http://localhost:8000/app/](http://localhost:8000/app/) for the 9-tab decision dashboard and [http://localhost:8000/PRESENTATION.html](http://localhost:8000/PRESENTATION.html) for the 12-slide review deck. *(Optional exact-solver tests and Day 4 MILP/CP-SAT runs require installing `requirements-optimization.txt` into `.venv`.)*

## Complete end-to-end run

Run all commands from the repository root. The standard-library path reproduces the simulator, reports, tests, dashboard, and deck without external packages.

### 1. Create the local environment

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
```

If `python3 -m venv` reports that `ensurepip` or `python3-venv` is unavailable, use your system Python package manager to install the matching `python3-venv` package, then recreate `.venv`.

### 2. Run the complete standard-library pipeline

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.generate \
  --output-dir data/demo --seed 42 --weeks 2 --skus 20
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.analyze_statistics \
  --output reports/day2_statistics.md --seed 42 --days 730 --skus 1600 --test-days 28
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.analyze_demand_forecasting \
  --output reports/day3_demand_forecasting.md --seed 42 --days 730 --skus 1600 --test-days 28
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.analyze_gaps \
  --output reports/day3_gap_model.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.analyze_model_ladder \
  --output reports/day3_model_ladder.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.analyze_optimization_extensions \
  --output reports/day4_extensions.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
```

This path does not run CP-SAT or HiGHS; those exact-solver tests are skipped until `requirements-optimization.txt` is installed.

### 3. Add LightGBM and exact optimization

Install the optional model and solver dependencies:

```bash
.venv/bin/python -m pip install -r requirements-models.txt
.venv/bin/python -m pip install -r requirements-optimization.txt
```

Then rerun the model ladder and exact plan comparison:

```bash
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.analyze_model_ladder \
  --output reports/day3_model_ladder.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.optimize_counts \
  --output reports/day4_optimizer.md --plan-csv reports/day4_count_plan.csv \
  --seed 42 --days 730 --skus 1600 --test-days 28 --solver-time-limit 30
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```

The optimizer writes a feasibility table, sensitivity rows, a 149-count demo plan in the current seeded report, and the solver status/bound/gap. A `FEASIBLE` status is not an optimality claim.

### 4. Launch the reviewer-facing outputs

```bash
.venv/bin/python -m http.server 8000
```

Open:

- Dashboard: `http://localhost:8000/app/`
- Deck: `http://localhost:8000/PRESENTATION.html`

Stop the server with `Ctrl+C`.

## Generated output map

| Path | Purpose |
|---|---|
| `data/demo/observed.csv` | Model-eligible demo observations |
| `data/demo/truth.csv` | Latent truth; evaluator-only |
| `reports/day2_statistics.md` | Statistical simulations and calibration diagnostics |
| `reports/day3_demand_forecasting.md` | Demand forecasting ladder |
| `reports/day3_gap_model.md` | Leakage-safe gap baseline |
| `reports/day3_model_ladder.md` | Heuristic, logistic, LightGBM/pure-Python GBDT, HMM, DLinear, and TFT-lite ladder |
| `reports/day4_count_plan.csv` | Concrete selected seven-day SKU count list |
| `reports/day4_optimizer.md` | Baseline, greedy, CP-SAT, HiGHS MILP, and sensitivity comparison |
| `reports/day4_extensions.md` | Associate routing, Pareto, and category/ghost-shortage extensions |
| `app/` | Local nine-tab reviewer dashboard |
| `PRESENTATION.html` | Local 12-slide keyboard-navigable deck |

## One-command demo alternatives

For the smallest data smoke test:

```bash
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.generate \
  --output-dir /tmp/perpetual-inventory-demo --seed 42 --days 14 --skus 20
```

For a full synthetic run with only standard-library dependencies:

```bash
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.analyze_model_ladder \
  --output reports/day3_model_ladder.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
```

For model and solver diagnostics, use the commands in [Complete end-to-end run](#complete-end-to-end-run).

## Requirements

- Python 3.10+
- The simulator and analysis commands use the Python standard library. The Day 4 exact solvers are optional dependencies.
- LightGBM dependencies are optional; install `requirements-models.txt` for the dependency-backed model ladder.

## Generate the demo data

From the project root:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.generate --output-dir data/demo --seed 42 --weeks 2 --skus 20
```

This writes `observed.csv` and `truth.csv`. The same arguments and seed reproduce the same rows. The files are intentionally split: use `observed.csv` for model inputs and `truth.csv` only for simulated labels and evaluation.
Default event rates, regime changes, and the initial panel size live in `configs/simulator.json`; command-line values override seed, weeks, and SKU count. Event-rate multipliers/probabilities can be set to zero for simulator ablations. The simulator includes compound theft, receiving errors, returns, transfers, e-commerce picks, spoilage, misplaced stock, POS mis-scans, off-system DSD receipts, forced zero-outs, and ABC-selected count labels; see [data_dictionary.md](data_dictionary.md) for what is observed versus simulator truth.

## Import and analyze M5 sales

The M5 files are in the local `m5-forecasting-accuracy/` directory. Import the validation sales file into a category-stratified 1,600-SKU, 728-day panel, then run the EDA:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.import_m5 \
  --sales-csv m5-forecasting-accuracy/sales_train_validation.csv \
  --output data/m5_ca1_daily.csv --store CA_1 --skus 1600 --days 728 --seed 42
PYTHONPATH=src python3 -m perpetual_inventory.analyze_m5 \
  --panel data/m5_ca1_daily.csv --output reports/day2_m5_eda.md
```

The generated panel and downloaded competition directory are ignored by Git; do not commit the raw dataset. If you need to download through KaggleHub instead, accept the rules for the [M5 Forecasting - Accuracy competition](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data), set up a virtual environment, install the optional dependency, and run:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-data.txt
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.import_m5 --download \
  --output data/m5_ca1_daily.csv --store CA_1 --skus 1600 --days 728 --seed 42
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.analyze_m5 \
  --panel data/m5_ca1_daily.csv --output reports/day2_m5_eda.md
```

The download uses the KaggleHub competition API and your authenticated Kaggle account. If KaggleHub reports `User is not authenticated`, configure KaggleHub authentication locally and rerun; do not paste credentials into the repository or chat. Manual download and `--sales-csv` do not require KaggleHub.

M5 provides observed sales, not inventory availability or verified uncensored demand. M5 EDA and forecasting therefore describe observed sales only. The optional simulator input described next is a controlled proxy scenario, not a way to infer M5 stockouts; see [DAY_2_NOTES.md](DAY_2_NOTES.md) for the censoring boundary and statistical interpretation.

The simulator can also use M5 as a controlled demand-path input. It calculates each SKU's demand prior from a separate 365-day warm-up and simulates from the following dates, retaining the source date and source category for provenance:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.generate \
  --output-dir data/m5_sim --days 730 --skus 1600 \
  --demand-source-csv m5-forecasting-accuracy/sales_train_validation.csv \
  --demand-source-store CA_1 --demand-warmup-days 365
PYTHONPATH=src python3 -m perpetual_inventory.analyze_gaps \
  --output reports/day3_gap_model_m5_proxy.md --days 730 --skus 1600 \
  --demand-source-csv m5-forecasting-accuracy/sales_train_validation.csv \
  --demand-source-store CA_1 --demand-warmup-days 365 \
  --test-days 28 --top-k 250
```

In this scenario the M5 observed sales are a proxy input, not verified latent demand; the simulator overlays its own inventory availability and event mechanisms. Results remain controlled simulation evidence and must not be reported as M5 stockout labels or real-store gap performance. The source date is provenance, while simulator dates and other category/price features remain synthetic. See [data_dictionary.md](data_dictionary.md) for the field-level contract.

For a synthetic censoring diagnostic (uses latent truth as an oracle, not real-world evidence):

```bash
PYTHONPATH=src python3 -m perpetual_inventory.analyze_simulation \
  --output reports/day2_simulation.md --seed 42 --days 730 --skus 1600
```

## Day 3: simulated gap-risk baseline

Train a standard-library logistic-regression baseline using only earlier labels from simulated cycle counts, then compare it with simple ranking heuristics on a later holdout:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.analyze_gaps \
  --output reports/day3_gap_model.md --seed 42 --days 730 --skus 1600 \
  --test-days 28 --top-k 250
```

The model forecasts next-day gaps from the preceding day's close. The report keeps full-population simulator-oracle results separate from labels observed at simulated counts, which follow a selective ABC schedule. Features exclude simulator truth, target-day observations, the target-day count adjustment, and post-count book balance. Read [DAY_3_NOTES.md](DAY_3_NOTES.md) and [reports/day3_gap_model.md](reports/day3_gap_model.md) for the method and measured results. M5 has no inventory-gap labels, so it is not used to train or validate this gap model.

## Day 4: count value and seven-day optimization

Install the optional CP-SAT and HiGHS dependencies into the project virtual environment, then run the reproducible plan comparison:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-optimization.txt
PYTHONPATH=src .venv/bin/python -m perpetual_inventory.optimize_counts \
  --output reports/day4_optimizer.md --plan-csv reports/day4_count_plan.csv \
  --seed 42 --days 730 --skus 1600 --test-days 28 --solver-time-limit 30
```

The command estimates item value from the Day 3 model risk, documents its economic assumptions, compares a do-nothing reference and a feasible compliance-only plan with ranked baselines, marginal greedy, OR-Tools CP-SAT, and SciPy/HiGHS MILP under the same capacity and aisle-setup constraints. The M5 demand-source options above may also be added to this command. See [DAY_4_NOTES.md](DAY_4_NOTES.md) for assumptions and limitations. These are simulated planning estimates, not measured ROI or an associate-level schedule.

## Run the tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

For CP-SAT and MILP integration tests, run the suite in the environment where `requirements-optimization.txt` is installed.

See [PROBLEM.md](PROBLEM.md) for target, objective, assumptions, and evaluation limits; see [data_dictionary.md](data_dictionary.md) for file and column semantics.

## Day 2–4 extended science modules (standard-library reproducible)

Run all additional statistical, forecasting, model-ladder, and optimization-extension pipelines with zero external dependencies:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.analyze_statistics --output reports/day2_statistics.md --seed 42 --days 730 --skus 1600 --test-days 28
PYTHONPATH=src python3 -m perpetual_inventory.analyze_demand_forecasting --output reports/day3_demand_forecasting.md --seed 42 --days 730 --skus 1600 --test-days 28
PYTHONPATH=src python3 -m perpetual_inventory.analyze_model_ladder --output reports/day3_model_ladder.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
PYTHONPATH=src python3 -m perpetual_inventory.analyze_optimization_extensions --output reports/day4_extensions.md --seed 42 --days 730 --skus 1600 --test-days 28 --top-k 250
```

## Day 5: 9-tab review dashboard and submission materials

The local 9-tab dashboard (`Problem`, `Data`, `Statistics`, `Forecasting`, `Gap prediction`, `Optimisation`, `What-if`, `Scale`, `Results`, plus a visible `Limitations` panel) reads all generated reports and plan CSVs (`reports/day2_*.md`, `reports/day3_*.md`, `reports/day4_*.md`, `reports/day4_count_plan.csv`, `reports/day4_candidates.csv`, and `data/demo/observed.csv`). Its What-if tab dynamically re-optimizes the feasible 7-day greedy aisle-bundle plan over the scored candidate pool when you vary labour budget, hurdles, recovery, or persistence.

Serve the repository root and open the dashboard:

```bash
python3 -m http.server 8000
```

Open [http://localhost:8000/app/](http://localhost:8000/app/).

The 12-slide keyboard-navigable [presentation](PRESENTATION.html), [limitations](LIMITATIONS.md), [AI usage record](AI_USAGE.md), and [scale/rollout design](SCALE_AND_ROLLOUT.md) complete the handoff. Scale and cost figures are planning assumptions that require benchmarking and current provider pricing. See [IMPLEMENTATION_GUIDE.md](IMPLEMENTATION_GUIDE.md) for project roadmap context.

## Repository agent skills

- [Implementation skill](.github/skills/perpetual-inventory-implementation/SKILL.md): implement project changes with senior-engineer discipline and preserve domain invariants.
- [Review skill](.github/skills/perpetual-inventory-review/SKILL.md): perform an evidence-based, read-only review against project-specific statistical, economic, and engineering standards.

See [DAY_2_NOTES.md](DAY_2_NOTES.md), [DAY_3_NOTES.md](DAY_3_NOTES.md), and [DAY_4_NOTES.md](DAY_4_NOTES.md) for experiment methods and limitations.
