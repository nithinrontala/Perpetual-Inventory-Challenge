---
name: perpetual-inventory-review
description: Review the Perpetual Inventory Challenge project as a senior engineer for correctness, data leakage, statistical validity, economic consistency, optimization feasibility, and maintainability.
---

# Perpetual Inventory Senior Review

Perform a rigorous, evidence-based review of the requested files or current project state. The review is read-only: do not edit files or silently fix findings. Focus on defects that can change results, invalidate claims, break reproducibility, leak information, or make a plan infeasible. Do not report style preferences as bugs.

## Establish review scope

1. Determine the requested scope (diff, module, or whole current project) and inspect the relevant implementation, callers, tests, configs, and documentation.
2. Read [PROBLEM.md](../../../PROBLEM.md) and [data_dictionary.md](../../../data_dictionary.md) before judging domain semantics. Use [IMPLEMENTATION_GUIDE.md](../../../IMPLEMENTATION_GUIDE.md) as the project roadmap, not as evidence that an unimplemented feature is defective.
3. Match criticism to project maturity. This repository began as a Day 1 synthetic prototype. Clearly declared follow-on work, such as a real-demand adapter, model, value calculator, optimizer, or full production app, is a roadmap gap—not automatically a bug. Flag it only when the current code or its claims misleadingly imply it exists.
4. Run relevant existing tests or commands when practical. If not run, say so. Never infer successful execution from reading code.

## Review standards

### Correctness and state

- Check the definition and sign of `G = book_on_hand - true_on_hand`.
- Trace receipt, sale, theft, spoilage, transfer, count, and adjustment state transitions. Ensure physical and ledger state are not conflated.
- Verify pre-count labels describe the state before adjustment and post-count values are not used to predict the same pre-count target.
- Look for impossible negative stock, duplicated events, off-by-one date/horizon errors, and incorrect count-policy schedules.

### Data boundaries and evaluation

- Check that truth-only columns never enter model features, public outputs, or app claims as observed data.
- Check time splits, feature availability, count-selection bias, treatment effects of counts, and oracle-vs-count-observed metric separation.
- Check that baselines and candidate models use the same test rows, label definition, and feasible count capacity.
- Treat synthetic performance as simulator evidence only. Flag any unsupported real-world, causal, or ROI claim.

### Economics and decision quality

- Check dimensions and signs in value formulas; identify double-counting between gap magnitude, lost units, margins, labour, and aisle setup.
- Verify material-gap thresholds and monetary assumptions are explicit, configurable where appropriate, and not represented as sourced facts without evidence.
- Check whether prediction quality is connected to feasible expected net value, calibration, and decision capacity—not just accuracy or ROC-AUC.
- Treat value-tree edges, recoverability, persistence, and demand-at-risk as assumptions until measured or sourced.

### Optimization and operations

When an optimizer exists, verify:

- daily item minutes plus aisle setup fit capacity;
- one aisle setup is charged per visited aisle/day, not accidentally omitted or charged per item;
- item/day/associate assignment is linked consistently;
- no duplicate item counts occur within the horizon;
- 90-day compliance is met or explicit slack/penalty is reported;
- solver time limits, bounds, infeasibility, and fallback behavior are surfaced;
- comparisons use matching constraints and include transparent heuristics.

Do not claim an optimizer defect when the optimizer has not yet been implemented. Instead, note a missing requirement only when asked to assess roadmap completeness.

### Engineering quality

- Check deterministic seeding, config validation, error reporting, output schemas, data volume/memory behavior, and reproducible commands.
- Check whether tests cover behavior and important edge cases rather than only implementation details.
- Check public interfaces, backwards compatibility, dependencies, and documentation affected by the change.
- Check readability for a teammate new to the repository: names should explain domain intent, control flow should be easy to follow, and algorithms/data structures should not be more clever than the problem requires.
- Treat unnecessary custom algorithms, indirection, duplication, deeply nested logic, and unexplained domain assumptions as maintainability concerns only when you can identify a concrete cost and recommend a simpler equivalent. Do not confuse personal style preferences with defects.
- Prefer concrete failure modes over speculative concerns.

## Finding threshold and severity

Report a finding only when supported by a specific code path, test result, or documented claim.

- **Critical:** likely invalidates core outputs or permits severe data contamination/security exposure; blocks use.
- **High:** materially wrong predictions, value estimates, or plans; important evaluation leakage; reproducibility failure.
- **Medium:** a meaningful edge case, operational failure, or misleading claim with bounded impact.
- **Low:** limited correctness/maintainability issue with a concrete consequence.

For each finding include:

1. Severity and concise title.
2. Exact file and line (or smallest relevant range).
3. What the code does and why it is wrong, with evidence.
4. Concrete impact on output, decisions, or users.
5. A focused recommended correction or test.

Do not pad the report with hypothetical risks, duplicate findings, or generic best practices. Distinguish verified defects from questions and roadmap gaps.

## Output format

Start with one sentence stating the scope and overall verdict. Then list findings from highest to lowest severity using:

```text
### [High] Concise issue
`path/to/file.py:line`
Evidence and impact.
Recommended fix/test.
```

If there are no actionable findings, say so plainly and state what was and was not validated. Finish with a short validation section listing commands actually run and their outcomes, plus any unverified assumptions that materially limit confidence.
