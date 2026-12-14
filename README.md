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

## Run the tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

See [PROBLEM.md](PROBLEM.md) for target, objective, assumptions, and evaluation limits; see [data_dictionary.md](data_dictionary.md) for file and column semantics.

## Repository agent skills

- [Implementation skill](.github/skills/perpetual-inventory-implementation/SKILL.md): implement project changes with senior-engineer discipline and preserve domain invariants.
- [Review skill](.github/skills/perpetual-inventory-review/SKILL.md): perform an evidence-based, read-only review against project-specific statistical, economic, and engineering standards.
