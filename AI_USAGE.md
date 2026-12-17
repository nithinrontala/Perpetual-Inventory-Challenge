# AI usage record

## Use in this project

AI assistance was used during the challenge implementation to help structure the work, draft and edit code and documentation, generate test ideas, inspect command failures, and iterate on the simulator, gap model, value model, and count planner. The repository owner remains responsible for checking the code, assumptions, data rights, and reported results.

No private retailer dataset or credential was intentionally provided to an external AI service as part of this project. The M5 files were downloaded by the user and remain local/ignored; the project uses only the generated M5-derived panel and its reported aggregates where applicable.

## Example of AI-assisted work rejected or revised

- An early version of the gap-model evaluation aligned a same-day label with that day's feature row. That timing could expose post-count state to a pre-count prediction. It was not retained: the target was shifted to the next day, predictors were restricted to the preceding close, and a temporal-boundary test was added.
- A sensitivity scenario can return a feasible incumbent before its time limit without proving optimality. The report was revised to include solver bound and relative gap, and documentation calls out `FEASIBLE` as distinct from `OPTIMAL`.
- For Day 5, a browser-side what-if planner that would silently imply an optimized alternative was not used. The implemented controls are explicitly labeled as revaluation of the fixed selected schedule; they do not claim to reoptimize.

These are engineering review decisions, not evidence that AI output is inherently correct. Generated code and prose were checked against project files, tests, and reproducible commands. Synthetic metrics and placeholder economic inputs remain clearly labeled.

## Verification expectations

- Re-run documented commands from the repository root and compare generated artifacts when practical.
- Review data lineage, feature timing, signs, units, optimizer constraints, and output schemas.
- Verify external data licenses and competition rules independently before redistribution.
- Do not use the generated prototype or its AI-assisted documentation as operational or financial advice.
