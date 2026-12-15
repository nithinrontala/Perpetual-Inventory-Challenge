# Perpetual Inventory Challenge

Day-one implementation of the perpetual inventory challenge: a formal problem statement and a small, seeded simulator. This first demo uses synthetic demand; it is not model or ROI evidence.

## Requirements

- Python 3.10+
- No third-party packages for the Day 1 simulator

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

## Run the tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

See [PROBLEM.md](PROBLEM.md) for target, objective, assumptions, and evaluation limits; see [data_dictionary.md](data_dictionary.md) for file and column semantics.

## Repository agent skills

- [Implementation skill](.github/skills/perpetual-inventory-implementation/SKILL.md): implement project changes with senior-engineer discipline and preserve domain invariants.
- [Review skill](.github/skills/perpetual-inventory-review/SKILL.md): perform an evidence-based, read-only review against project-specific statistical, economic, and engineering standards.

See [DAY_2_NOTES.md](DAY_2_NOTES.md) for the statistical answers and Day 2 status.
