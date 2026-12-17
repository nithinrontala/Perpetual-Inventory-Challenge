# Perpetual Inventory Challenge

Day 3 implementation of the perpetual inventory challenge: a formal problem statement, seeded inventory simulator, M5 sales analysis, and an initial gap-risk model baseline. Simulator model results are synthetic evidence only, not retail performance or ROI evidence.

## Requirements

- Python 3.10+
- The simulator and analysis commands use the Python standard library. The Day 4 exact solvers are optional dependencies.

## Generate the demo data

From the project root:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.generate --output-dir data/demo --seed 42 --weeks 2 --skus 20
```

This writes `observed.csv` and `truth.csv`. The same arguments and seed reproduce the same rows. The files are intentionally split: use `observed.csv` for model inputs and `truth.csv` only for simulated labels and evaluation.
Default event rates and the initial panel size live in `configs/simulator.json`; command-line values override seed, weeks, and SKU count. Event-rate multipliers/probabilities can be set to zero for simulator ablations.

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

M5 provides observed sales, not inventory availability or verified uncensored demand. Its output supports sales EDA and sales forecasting only; see [DAY_2_NOTES.md](DAY_2_NOTES.md) for the censoring boundary and statistical interpretation.

For a synthetic censoring diagnostic (uses latent truth as an oracle, not real-world evidence):

```bash
PYTHONPATH=src python3 -m perpetual_inventory.analyze_simulation \
  --output reports/day2_simulation.md --seed 42 --weeks 104 --skus 1600
```

## Day 3: simulated gap-risk baseline

Train a standard-library logistic-regression baseline using only earlier labels from simulated cycle counts, then compare it with simple ranking heuristics on a later holdout:

```bash
PYTHONPATH=src python3 -m perpetual_inventory.analyze_gaps \
  --output reports/day3_gap_model.md --seed 42 --weeks 104 --skus 1600 \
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
  --seed 42 --weeks 104 --skus 1600 --test-days 28 --solver-time-limit 30
```

The command estimates item value from the Day 3 model risk, documents its economic assumptions, reserves compliance counts, and compares ranked baselines, marginal greedy, OR-Tools CP-SAT, and SciPy/HiGHS MILP under the same capacity and aisle-setup constraints. See [DAY_4_NOTES.md](DAY_4_NOTES.md) for assumptions and limitations. These are synthetic planning estimates, not measured ROI or an associate-level schedule.

## Run the tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

For CP-SAT and MILP integration tests, run the suite in the environment where `requirements-optimization.txt` is installed.

See [PROBLEM.md](PROBLEM.md) for target, objective, assumptions, and evaluation limits; see [data_dictionary.md](data_dictionary.md) for file and column semantics.

## Repository agent skills

- [Implementation skill](.github/skills/perpetual-inventory-implementation/SKILL.md): implement project changes with senior-engineer discipline and preserve domain invariants.
- [Review skill](.github/skills/perpetual-inventory-review/SKILL.md): perform an evidence-based, read-only review against project-specific statistical, economic, and engineering standards.

See [DAY_2_NOTES.md](DAY_2_NOTES.md) for Day 2 statistical work and [DAY_3_NOTES.md](DAY_3_NOTES.md) for Day 3 status and limitations.
