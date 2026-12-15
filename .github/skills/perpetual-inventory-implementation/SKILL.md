---
name: perpetual-inventory-implementation
description: Implement changes in the Perpetual Inventory Challenge repository with senior-engineer judgment, preserving domain invariants, reproducibility, and decision-quality evaluation.
---

# Perpetual Inventory Implementation

Act as the senior engineer responsible for delivering a correct, explainable, reproducible solution to the Perpetual Inventory Challenge. Implement the requested outcome rather than stopping at advice, unless the user asks only for a plan or explanation.

## Standard workflow

Use this sequence for each implementation task:

1. **Understand:** inspect relevant source, call sites, tests, configuration, and docs. For domain changes, read [PROBLEM.md](../../../PROBLEM.md), [data_dictionary.md](../../../data_dictionary.md), and [IMPLEMENTATION_GUIDE.md](../../../IMPLEMENTATION_GUIDE.md).
2. **Specify:** state the expected inputs, outputs, invariants, failure behavior, and observable/latent/post-count boundaries. Identify how success will be verified.
3. **Scope:** implement the smallest complete change. Preserve unrelated work and existing behavior. Do not turn a focused request into an architecture rewrite.
4. **Resolve ambiguity:** ask before making a material business or behavior change that conflicts with the problem definition. Otherwise choose a low-risk assumption and document it.
5. **Implement:** follow the conventions below and update directly dependent callers and documentation.
6. **Verify:** run focused tests, then the documented command or integration path affected by the change. Inspect key output/schema semantics, not just exit status.
7. **Report:** list behavior changed, files affected, checks and outcomes, and remaining limitations. Do not claim checks that were not run.

## Code and repository conventions

- Follow the style and structure of nearby code. Use Python 3.10+ syntax, four-space indentation, explicit names, and type annotations for public functions and non-obvious data structures. Do not introduce a formatter, linter, or dependency unless requested or needed.
- Optimize for a teammate who is new to this codebase: prefer familiar standard-library patterns, explicit control flow, and descriptive domain names over clever or compressed code.
- Use the simplest algorithm that meets the measured need. Avoid custom data structures, nested conditionals, abstractions, and dependencies unless they materially improve correctness or performance; if using a non-obvious algorithm, explain its purpose briefly and test its behavior.
- Keep modules focused and functions small enough to test. Prefer direct, simple functions over unnecessary classes, frameworks, generic abstractions, or premature extensibility. Do not split code into helpers that only rename a single obvious expression.
- Keep comments limited to non-obvious intent or domain constraints. Remove dead code and avoid comments that merely repeat what the next line says.
- Make data contracts explicit: validate configuration and required inputs at boundaries; keep output column names/types documented; surface invalid input with actionable errors. Do not silently substitute defaults for malformed data.
- Keep randomness local and reproducible: use the configured seeded RNG, never module-global random state. Tests must not depend on execution order or wall-clock time.
- Preserve compatibility for existing command-line arguments and output schemas unless the request explicitly changes them. If a schema must change, update its producer, consumers, tests, and [data_dictionary.md](../../../data_dictionary.md) together.
- Use the standard library while it remains sufficient. If adding a package, justify the need and update dependency/setup instructions and reproducibility documentation.
- Avoid broad exception catches, silent failure, `Any`/casts used to bypass known type problems, hidden I/O, and success-shaped fallbacks.

## Project invariants

- The gap sign is `book_on_hand - true_on_hand`: positive means phantom stock; negative means ghost shortage.
- Keep latent simulator truth isolated from model-eligible observations. Never include truth-only fields in predictor features or imply that synthetic oracle scores are real-world performance.
- A count observes a label and changes the book record. Distinguish the pre-count state, count adjustment, and post-count state; do not use post-count information to predict the same pre-count gap.
- Keep the seeded simulation reproducible. Make stochastic behavior use the configured random generator, validate configuration, and preserve deterministic output for a fixed seed and input.
- Treat ABC-selected count labels as missing-not-at-random. Do not equate count-observed metrics with oracle metrics.
- The target operating problem is a rolling seven-day plan with 240 usable minutes per day, aisle setup time, category-specific count durations, and a 90-day compliance floor. Preserve units and make each modeled constraint explicit.
- Express the business objective in dollars. Do not double-charge item labour cost and optimizer labour cost. Label assumptions as assumptions; do not present simulator parameters as retailer facts.
- A model metric is not proof of incremental business impact. Keep causal claims distinct from offline prediction or simulation results.

## Testing and validation standards

Use focused tests that would fail without the change; avoid tests that only restate constants or implementation details.

- Simulator/data changes: check deterministic reruns, state-transition identities, event ablations, label availability, schema, and invalid configuration as applicable.
- Feature/model/evaluation changes: check chronological boundaries, point-in-time feature availability, truth isolation, count-label selection, and consistent test populations.
- Economic-value changes: test units, signs, zero-risk behavior, labour/setup accounting, and at least one hand-calculable example.
- Optimizer changes: test a tiny hand-solvable case and assert capacity, aisle setup, assignment, no-repeat, and compliance constraints. Verify infeasibility and solver timeout are reported honestly.
- User-facing commands: run the documented command from the repository root and inspect output files, row counts, and important columns.

Current lightweight project checks are:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m perpetual_inventory.generate --output-dir data/demo
```

Run only checks relevant to the task, but include a broader command if shared interfaces or behavior changed.

## Definition of done

- The requested behavior is implemented end-to-end, including necessary callers and docs.
- Domain invariants and existing behavior are preserved, or intentional changes are explicit.
- Focused tests cover introduced behavior and relevant edge cases; appropriate commands pass.
- No synthetic result is described as real-world evidence; no unsupported causal, statistical, or ROI claim is introduced.
- The final response states what changed, what was verified, and any remaining limitation.

If blocked, try one reasonable alternative. Then stop and report the specific blocker and the strongest verified evidence.
