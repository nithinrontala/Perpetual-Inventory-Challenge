# Problem formulation

## Executive statement

For one retail store, estimate which SKU records are materially wrong and select a feasible seven-day cycle-count plan that maximizes expected net economic value. The plan must respect limited associate time, aisle setup time, category-specific count durations, and a 90-day count-compliance requirement. The first implementation is a controlled simulation, not evidence of production ROI.

## Scope and notation

| Symbol | Definition |
|---|---|
| \(i \in I\) | SKU in the one-store assortment (about 1,600 in the target problem) |
| \(t\) | Daily observation time; features are available after that day's transactions close |
| \(h \in \{1,\ldots,14\}\) | Prediction horizon in days |
| \(a(i)\) | Aisle assigned to SKU \(i\) |
| \(d \in D=\{1,\ldots,7\}\) | Day in the rolling count-plan horizon |
| \(w \in W\) | Count-capable associate |
| \(B_{i,t}\) | Book on-hand after recorded transactions, before a count |
| \(T_{i,t}\) | Latent true physical on-hand before a count |
| \(G_{i,t}=B_{i,t}-T_{i,t}\) | Inventory gap: positive is phantom stock; negative is ghost shortage |
| \(X_{i,d}\in\{0,1\}\) | Whether SKU \(i\) is counted on plan day \(d\) |
| \(Y_{a,d}\in\{0,1\}\) | Whether aisle \(a\) is visited on plan day \(d\) |
| \(Z_{i,w,d}\in\{0,1\}\) | Whether associate \(w\) is assigned to count SKU \(i\) on day \(d\) |

### Prediction target

The primary target is the probability of a material gap at each horizon:

\[
p_{i,t,h}=\Pr(M_{i,t+h}=1\mid \mathcal{O}_{i,\le t}),
\]

where \(\mathcal{O}_{i,\le t}\) is the information legitimately observable through close of day \(t\), and:

\[
M_{i,t}=1\quad\text{iff}\quad |G_{i,t}|\ge 2
\quad\text{or}\quad |G_{i,t}|\times \text{unit price}_i\ge \$10.
\]

The two-unit and ten-dollar cutoffs are **initial operating assumptions**, not industry facts. Sensitivity runs must vary them. Alongside \(p\), estimate signed gap magnitude (at least a conditional mean; quantiles are preferred) so that positive and negative discrepancies are not treated as economically identical. Prediction and action are distinct: a high probability alone does not guarantee that counting is worthwhile.

The initial Day 3 classifier implements only the one-day-ahead material-gap probability. It does not yet estimate signed magnitude or the full 1–14 day horizon set.

### Decisions and constraints

The decision is a seven-day count schedule, not a probability ranking. The target operating envelope is three count-capable associates and 240 usable minutes per store per day. Each item takes 0.8–3.5 minutes depending on its attributes; visiting an aisle consumes four setup minutes once per aisle per day. Each SKU must be counted at least once within 90 days. The simulator prototype uses simplified associate availability; the optimizer must represent the full daily capacity and aisle setup explicitly.

### Economic objective

For SKU \(i\) and day \(d\), define gross expected count benefit as:

\[
R_{i,d} =
p_{i,d}\times E[|G_{i,d}|\mid M=1]\times
\text{recovery}_{i}\times\text{remaining-impact-days}_{i,d}\times
\text{daily-units-at-risk}_{i,d}\times\text{unit-margin}_{i}.
\]

This is a deliberately simplified starting point. The later value model must prevent double-counting gap magnitude and daily units at risk, and should separate:

- phantom-inventory benefit: preventing missed replenishment and recovering otherwise-lost margin;
- ghost-shortage benefit: reducing over-ordering, carrying cost, spoilage, or markdown exposure;
- count cost: labour minutes multiplied by a loaded labour rate;
- aisle setup cost: setup minutes and their opportunity cost;
- false-positive/opportunity cost: time spent on a count that does not resolve a material, actionable issue.

Use expected **net dollars** as the optimiser objective. Count labour and aisle setup can either be included in per-item net value or charged in the optimiser, but never both.

Initial value-tree inputs for experiments are assumptions to replace with sourced or measured evidence:

| Link / input | Day-one value | Status |
|---|---:|---|
| Phantom book stock suppresses a book-stock-based replenishment trigger | 1.0 conditional on the trigger rule | Simplified simulator rule |
| Fraction of at-risk units recovered through substitution | 0.30 | Unvalidated working assumption; test 0.0–0.6 |
| Fraction of remaining at-risk baskets abandoned | 0.05 | Unvalidated working assumption; test 0.0–0.2 |
| Gross margin | 30% of simulated selling price | Synthetic default; test 15%–45% |
| Loaded labour cost | $0.35/minute ($21/hour) | Placeholder only; test $0.20–$0.60/minute |
| Aisle setup time | 4 minutes per aisle visit | Assignment constraint |

The first simulator does not yet identify all these effects. They are explicit placeholders for the value model, not claims about observed retailer economics. Report which outputs change materially when they move.

### Day 4 prototype objective

The current count-value baseline has only a probability of a material gap, not its sign or magnitude. For an explicit first scenario, estimate phantom-gap benefit as:

\[
E[V_i^{gross}] =
P(M_i)\times s_{phantom}\times r_i\times L_i\times \lambda_i\times m_i,
\]

where \(s_{phantom}=0.5\) is the assumed share of material gaps that are phantom, \(r_i=0.7\) is assumed count recovery, \(L_i=3.5\) assumed remaining impact days, \(\lambda_i\) is the simulated demand-rate prior, and \(m_i\) is the simulated unit margin. The expected item net value subtracts count minutes times the loaded labour rate once; the optimizer separately subtracts four minutes of setup labour per visited aisle/day. No separate false-positive penalty is added. The objective omits ghost-shortage benefits and holds the one-day-ahead risk estimate constant across the week. These are explicit prototype limitations, not calibrated financial estimates.

## Metrics

| Level | Metrics |
|---|---|
| Model | PR-AUC, precision@k, calibration, signed-gap error/interval coverage |
| Decision | Net dollars recovered per labour hour, precision at feasible daily count capacity, counts per material gap found, capacity use, compliance |
| Business | Record accuracy, unknown on-shelf availability, shrink/overstock impact, incremental sales |

The initial offline work can measure model and decision metrics against simulator truth. It cannot establish incremental sales or causal business impact.

## Evaluation and identification limits

Physical truth is normally observed only when an item is counted. Historic counts follow a legacy ABC policy, so labels are missing-not-at-random. Train using only count-observed labels and observable features; keep simulator truth in a separate evaluation artifact. Report both count-observed performance and oracle performance on held-out simulated days. Do not mix the two.

A count changes the system by revealing a discrepancy and allowing a book adjustment. It also changes which labels are observed. Offline rankings therefore do not prove that the plan caused more sales. A future field evaluation should randomize at a level that limits aisle/store contamination, preserve compliance counts, measure adherence, and compare incremental outcomes against a pre-specified control.

## Assumptions register

| Assumption | Status | How to test or replace |
|---|---|---|
| Daily demand can be grounded in a public retail panel | Unverified until a dataset is loaded | Use M5 or Favorita and compare demand intermittency and seasonality |
| Ten challenge categories can be mapped to public item data | Simplifying assumption | Label mapped categories as synthetic metadata |
| The unit/day gap target predicts count value | Design hypothesis | Compare against signed regression/state-estimation alternatives |
| Counts resolve a category-dependent fraction of issues | Unverified | Sensitivity analysis, then field measurement |
| Gap persistence and replenishment response can be estimated | Unverified | Simulate first; instrument receipts, adjustments, and shelf availability |
| Count selection is historically biased | Explicit simulation condition | Compare legacy-policy labels with fully observed simulator truth |
| The one-store plan generalizes to a chain | Not assumed | Address through scale design and staged rollout, not extrapolated claims |

## Day-one prototype boundary

The current simulator is deterministic for a fixed seed and creates observable and truth files separately. It uses synthetic demand rather than M5/Favorita. It includes simplified theft, receiving discrepancies, spoilage, POS mis-scan, off-system DSD receipts, misplaced stock, and ABC-like count labels. The remaining return/transfer mechanisms, a full category-specific 1,600-SKU configuration, real demand adapter, model, value calculator, and optimizer are follow-on work. No accuracy or ROI claims should be made from the small demo.
