# AI usage record

## Use in this project

AI assistance was used during the challenge implementation to help structure the work, draft and edit code and documentation, generate test ideas, inspect command failures, and iterate on the simulator, gap model, value model, and count planner. The repository owner remains responsible for checking the code, assumptions, data rights, and reported results.

No private retailer dataset or credential was intentionally provided to an external AI service as part of this project. The M5 files were downloaded by the user and remain local/ignored; the project uses only the generated M5-derived panel and its reported aggregates where applicable.

## Example of AI-assisted work rejected or revised

- An early version of the gap-model evaluation aligned a same-day label with that day's feature row. That timing could expose post-count state to a pre-count prediction. It was not retained: the target was shifted to the next day, predictors were restricted to the preceding close, and a temporal-boundary test was added.
- A sensitivity scenario can return a feasible incumbent before its time limit without proving optimality. The report was revised to include solver bound and relative gap, and documentation calls out `FEASIBLE` as distinct from `OPTIMAL`.
- An initial draft of the Module 03 forecasting summary claimed aggregate error rose during gap periods (`MAE during gap > MAE no gap`). Checking the actual simulator report showed the opposite (`0.712` vs `0.795`) due to category volume mix (low-volume Health & Beauty carrying `26.7%` gaps vs high-volume Dairy carrying `3.2%`). The prose was corrected to report the exact observed mix mechanism.
- An early version of the browser dashboard only rescaled the fixed selected CSV schedule under what-if assumptions. It was upgraded to dynamically re-optimize a greedy aisle-bundle schedule over `reports/day4_candidates.csv` while explicitly labeling that browser re-optimization uses the greedy heuristic rather than exact MILP.
- Pure-Python and dependency-backed model results were kept separate. The LightGBM and exact-solver runs were promoted only after installing the documented environment dependencies and rerunning the full test suite. The existing TFT-lite implementation was not renamed or described as a maintained-library TFT; a real TFT training run remains future work.

These are engineering review decisions, not evidence that AI output is inherently correct. Generated code and prose were checked against project files, tests, and reproducible commands. Synthetic metrics and placeholder economic inputs remain clearly labeled.

## Verification expectations

- Re-run documented commands from the repository root and compare generated artifacts when practical.
- Review data lineage, feature timing, signs, units, optimizer constraints, and output schemas.
- Verify external data licenses and competition rules independently before redistribution.
- Do not use the generated prototype or its AI-assisted documentation as operational or financial advice.
