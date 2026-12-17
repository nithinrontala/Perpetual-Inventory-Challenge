# Problem formulation

## Executive statement

Every store in a retail chain operates on a perpetual inventory ledger (`SOH`), and academic audits show that ledger disagrees with physical shelf reality more often than not—because phantom stock suppresses automatic replenishment triggers while ghost shortages drive over-ordering and waste. We cannot physically count all 1,600 SKUs in `STORE_0001` (or 40,000 SKUs at chain scale); we have **four usable hours of associate labour per day** (240 minutes across three associates) and a **four-minute aisle setup penalty** every time an associate opens a new aisle. This system separates **prediction** from **decision**: it first estimates calibrated probabilities and signed magnitudes of material inventory discrepancies from strictly pre-count observable data, then solves a constrained seven-day schedule deciding **which SKUs to count, on which day, and by which associate** to maximise expected **net economic dollars recovered** while guaranteeing 90-day compliance. The current prototype runs on a controlled single-store simulator with M5 sales context; its financial figures are transparent, sensitivity-tested assumptions rather than production ROI evidence.

---

## Scope, sets, and formal notation

The prototype models `STORE_0001` over 104 weeks (730 daily periods) across 10 retail categories and roughly 1,600 SKUs, producing a rolling 7-day operational count plan (`d ∈ D = {1, …, 7}`) with prediction horizons `h ∈ {1, …, 14}` days.

| Symbol | Type | Definition |
|---|---|---|
| $i \in I$ | Set / index | Store assortment SKUs ($|I| \approx 1{,}600$ in `STORE_0001`) |
| $c(i) \in C$ | Mapping | Product category of SKU $i$ ($|C| = 10$ categories) |
| $a(i) \in A$ | Mapping | Physical aisle / bay assigned to SKU $i$ |
| $t \in \{1, \ldots, T\}$ | Time index | Daily close-of-day index ($T = 730$) |
| $h \in H = \{1, \ldots, 14\}$ | Horizon | Forward prediction horizon in days |
| $d \in D = \{1, \ldots, 7\}$ | Plan day | Day index in the rolling 7-day count schedule |
| $w \in W = \{W_1, W_2, W_3\}$ | Set / index | Count-capable store associates |
| $\mathcal{O}_{i,\le t}$ | Information set | Observable history for SKU $i$ through close of day $t$ (excludes latent truth and target-day post-count state) |
| $B_{i,t}$ | State (observed) | Book on-hand after recorded transactions on day $t$, prior to any cycle-count adjustment |
| $T_{i,t}$ | State (latent) | Physical on-hand on shelf + accessible backroom prior to any cycle count |
| $G_{i,t} = B_{i,t} - T_{i,t}$ | Random variable | Inventory gap: $G_{i,t} > 0$ is **phantom inventory**; $G_{i,t} < 0$ is **ghost shortage** |
| $M_{i,t} \in \{0,1\}$ | Binary target | Material gap indicator: $1$ iff $|G_{i,t}| \ge \theta_u$ or $|G_{i,t}| \cdot \text{price}_{i,t} \ge \theta_{\$}$ |
| $\tau_i$ | Parameter | Count duration in minutes for SKU $i$ ($0.8\text{–}3.5$ min by category, facings, backroom) |
| $\sigma_a$ | Parameter | Aisle setup cost in minutes per visited aisle-day ($\sigma_a = 4.0$ min) |
| $C_{w,d}$ | Parameter | Usable count minutes for associate $w$ on day $d$ ($\sum_{w} C_{w,d} = 240$ min/day) |
| $\kappa_{i,w} \in \{0,1\}$ | Parameter | Skill compatibility indicator ($1$ if associate $w$ can count SKU $i$, e.g., locked cases / service counter) |
| $L_i$ | Parameter | Days elapsed since SKU $i$'s last completed cycle count at start of horizon |
| $R$ | Parameter | Maximum compliance recount interval ($R = 90$ days) |
| $X_{i,d} \in \{0,1\}$ | Decision variable | $1$ if SKU $i$ is scheduled for physical count on day $d$ |
| $Y_{a,d} \in \{0,1\}$ | Decision variable | $1$ if aisle $a$ is opened on day $d$ (incurs setup $\sigma_a$) |
| $Z_{i,w,d} \in \{0,1\}$ | Decision variable | $1$ if associate $w$ is assigned to count SKU $i$ on day $d$ |
| $U_{a,a',d} \in \{0,1\}$ | Decision variable | Optional routing edge if associate visits aisle $a'$ directly after $a$ on day $d$ |

---

## Unambiguous prediction target

To separate **what is uncertain** from **what we decide**, we explicitly distinguish three candidate learning framings:

1. **Primary classification target (actionable discrepancy):**
   $$p_{i,t,h} = \Pr\!\left(M_{i,t+h} = 1 \;\middle|\; \mathcal{O}_{i,\le t}\right), \quad M_{i,t} = \mathbb{I}\!\left(|G_{i,t}| \ge 2 \;\lor\; |G_{i,t}| \cdot \text{unit\_price}_{i,t} \ge \$10\right).$$
   *Why this target?* Counting a 1-unit error on a \$0.79 item wastes more labour than the discrepancy costs; thresholding in both units ($\theta_u = 2$) and retail value ($\theta_{\$} = \$10$) aligns the label with economically actionable discrepancies. Both cutoffs are configurable operating assumptions tested in sensitivity analysis.
2. **Auxiliary signed-gap regression target:**
   $$\hat{g}_{i,t,h} = \mathbb{E}\!\left[G_{i,t+h} \;\middle|\; \mathcal{O}_{i,\le t}\right], \qquad \hat{q}^{(\alpha)}_{i,t,h} = \text{Quantile}_{\alpha}\!\left(G_{i,t+h} \;\middle|\; \mathcal{O}_{i,\le t}\right).$$
   *Why needed?* Phantom inventory ($G > 0$) and ghost shortages ($G < 0$) trigger asymmetric P&L mechanisms.
3. **Latent state-estimation framing (posterior over physical stock):**
   $$b_{i,t}(k) = \Pr\!\left(T_{i,t} = k \;\middle|\; \mathcal{O}_{i,\le t}\right), \quad k \in \{0, \ldots, K_{\max}\}.$$
   A Bayesian filter updates beliefs over true stock after every observed sales day and receipt, naturally outputting both $p_{i,t,1}$ and expected phantom stockout risk.

**Prediction vs. decision boundary:** Probability $p_{i,t,h}$ never dictates the count list by itself. A high-probability slow-moving low-margin item in a distant aisle can have negative expected net value, whereas a moderate-probability high-margin item in an already-open aisle can be worth counting.

---

## Value tree: from inventory gap to P&L

Every edge below assigns an explicit working coefficient and tags its epistemic status as **[Verifiable]**, **[Unverifiable]** (without new field instrumentation), or **[Deliberately simplifying]**.

```text
Gap G(i,t) = B(i,t) - T(i,t)
│
├── G > 0 (Phantom inventory, assumed share s_phantom = 0.50 [Simplifying])
│    └── Suppresses reorder trigger when B > reorder_point >= T  [Verifiable in sim: p_suppress = 1.0]
│         └── Unobserved on-shelf OOS lasting L_c(i) days (base 3.5d [Unverifiable]; cat. 2.5–7.0d)
│              ├── Direct lost sales:  (1 - s_sub) * lambda_i * L_c * margin_i
│              │     [s_sub = 0.30 substitution recovery, Gruen & Corsten 2007 benchmark; margin = 0.30 * price]
│              ├── Substitution margin delta: s_sub * lambda_i * L_c * (margin_sub - margin_i)
│              │     [Simplified to 0 delta in base prototype; tested in sensitivity]
│              ├── Basket abandonment:  alpha_abandon * (1 - s_sub) * lambda_i * L_c * basket_margin
│              │     [alpha_abandon = 0.05 [Unverifiable], basket_margin = $4.50 -> +$0.225/unrecovered event]
│              ├── Long-run trip / churn loss: alpha_churn * lost_unit_margin  [0.08 multiplier [Unverifiable]]
│              └── E-commerce phantom pick-fail labour: share_ecomm (0.05) * pick_fail_cost ($0.80) [Unverifiable]
│
├── G < 0 (Ghost shortage, assumed share 1 - s_phantom = 0.50 [Simplifying])
│    └── Over-ordering / premature replenishment
│         ├── Holding & working capital cost: |G| * unit_cost * daily_carry (0.0005/day) * L_ghost [Simplifying]
│         └── Perishable spoilage / markdown exposure: |G| * unit_cost * spoil_risk_c
│               [spoil_risk_c = 0.18 Fresh/Bakery/Dairy/Meat; 0.02 Ambient]
│
└── Count intervention cost (incurred regardless of outcome)
     ├── Direct item labour: tau_i * w_rate   [$0.35/min = $21/hr loaded [Simplifying]]
     ├── Aisle setup labour: sigma_a * w_rate [4.0 min * $0.35/min = $1.40 per visited aisle-day]
     └── False-positive opportunity cost: captured implicitly via binding 240-min daily capacity constraint
```

### Sanity check against retail reality

Industry shrink typically runs **1%–2% of sales** (NRF) and phantom/OOS margin loss sits in the same **0.5%–2.0% of sales** band. For `STORE_0001` (~1,600 SKUs × ~1.0 unit/day × ~$4.50 avg price ≈ \$7,200/day, or **\$2.63M/year** revenue), 1%–2% recoverable OOS margin loss corresponds to **\$8,000–\$16,000/year** in gross margin—roughly **\$22–\$45/day** across the store, or **\$150–\$315/week** before labour. In our base 7-day simulator run, gross benefit across 149 selected counts is **\$117.12/week** (\$16.73/day), sitting squarely inside that physical magnitude. Any formulation claiming thousands of dollars per week from 1,600 SKUs would violate conservation of store revenue.

---

## Decision objective and constraints

### Objective (in net dollars, charged once)

$$\max_{X,Y,Z}\; \sum_{i \in I} \sum_{d \in D} v_{i,d}\, X_{i,d} \;-\; \sum_{a \in A} \sum_{d \in D} \left(w_{\text{rate}}\,\sigma_a\right) Y_{a,d} \;-\; \lambda_{\text{bal}} \sum_{w \in W} \sum_{d \in D} \delta_{w,d} \;-\; \lambda_{\text{cat}} \sum_{c \in C} \sum_{d \in D} s_{c,d}$$

where $v_{i,d} = \text{EV}^{\text{gross}}_{i,d} - w_{\text{rate}}\,\tau_i$ already subtracts item count labour **once** (never double-charged in the optimizer), and $w_{\text{rate}}\,\sigma_a$ charges aisle setup **once per opened aisle-day**.

### Hard vs. soft constraints

**Hard constraints (must hold for operational feasibility):**
1. **No repeat count in horizon:** $\sum_{d \in D} X_{i,d} \le 1 \quad \forall i \in I$.
2. **Aisle opening linkage:** $X_{i,d} \le Y_{a(i),d} \quad \forall i \in I,\, d \in D$.
3. **Associate assignment linkage:** $\sum_{w \in W} Z_{i,w,d} = X_{i,d} \quad \forall i \in I,\, d \in D$.
4. **Skill compatibility:** $Z_{i,w,d} \le \kappa_{i,w} \quad \forall i \in I,\, w \in W,\, d \in D$.
5. **Associate daily capacity (aggregate 240 min/day):**
   $\sum_{i \in I} \tau_i\, Z_{i,w,d} + \sigma_a \sum_{a \in A} Y_{a,w,d} \le C_{w,d}$ (in the aggregate core MILP/CP-SAT, $\sum_{i}\tau_i X_{i,d} + \sigma_a\sum_{a}Y_{a,d} \le 240$; in the associate-rostered extension, enforced per $w$ with shared aisle setup).
6. **90-day compliance floor:** $\sum_{d=1}^{\min(|D|,\, R - L_i)} X_{i,d} = 1$ for every SKU with $L_i + |D| \ge R$.

**Soft constraints (penalised slack to prevent artificial infeasibility):**
7. **Workload balance across associates:** $|\sum_i \tau_i Z_{i,w,d} - \bar{T}_d| \le \Delta_{\text{bal}} + \delta_{w,d}$ ($\delta_{w,d} \ge 0$).
8. **Category coverage floor:** $\sum_{i: c(i)=c} \sum_{d \in D} X_{i,d} + s_{c,d} \ge m_c$ ($s_{c,d} \ge 0$).

---

## Three-level metric hierarchy

| Level | Primary metrics | How they link downstream |
|---|---|---|
| **1. Model** | PR-AUC (Average Precision), Precision@250, Brier score, 10-bin ECE, signed-gap MAE & 80% conformal coverage | Better ranking concentrates true gaps in top-250; calibration ensures $p \cdot V$ isn't biased across categories when feeding the optimizer |
| **2. Decision** | Net expected \$ recovered, Net \$/labour hour, counts-to-find-one-gap ($1/\text{Precision}@k$), capacity utilisation, compliance adherence, solver optimality gap | Links prediction directly to scarce 240-min/day store labour and aisle-setup bundling |
| **3. Business** | Record accuracy ($|G|=0$), unknown shelf availability (OSA), shrink/spoilage rate, incremental sales & gross margin | Realized P&L outcomes; cannot be inferred from offline metrics alone |

---

## The counterfactual evaluation problem

Every cycle count is an **intervention**: counting SKU $i$ at $t$ discovers the discrepancy and posts an adjustment $A_{i,t} = -G_{i,t}$, resetting the gap to zero. Therefore:
1. We never observe the counterfactual sales trajectory that *would have occurred* had we not counted $i$.
2. Historical labels are **missing-not-at-random (MNAR)** because legacy counts followed an ABC schedule rather than random assignment.
3. **Evaluation strategy:**
   - *Offline (simulator):* Report **oracle evaluation** (all 44,800 holdout SKU-days) strictly separately from **count-observed MNAR evaluation**, plus **inverse-propensity weighting (IPW)** on legacy selection propensities and **quasi-random 90-day compliance counts** as an unbiased check.
   - *Online (field):* Reserve $\varepsilon = 5\%$ (12 min/day) for logged randomized exploration and evaluate causal lift via a **cluster-randomized store/aisle field experiment** (Module 02 Q12 / Scale design).

---

## Assumptions register

| Assumption | Epistemic tag | Current status | How to test or replace |
|---|---|---|---|
| Public M5 sales reflect realistic grocery intermittency | **Verifiable** (for sales) | Verified in M5 EDA (`reports/day2_m5_eda.md`); availability is unobserved | Compare ADI/CV² quadrants; never treat M5 zeros as uncensored demand |
| Ten challenge categories map onto store SKUs | **Deliberately simplifying** | Synthetic metadata in simulator | Replace with merchant hierarchy table in retailer data |
| Material threshold $\|G\|\ge 2 \lor \|G\|\cdot p \ge \$10$ | **Deliberately simplifying** | Operating rule in `PROBLEM.md` & `simulator.py` | Vary threshold in What-if & sensitivity runs |
| Phantom share $s_{\text{phantom}} = 0.50$ | **Deliberately simplifying** | Base scenario uses uniform 0.50; signed model also estimated | Replace with calibrated signed-gap model $\Pr(G>0 \mid \mathcal{O})$ |
| Count recovery $r_c \in [0.55, 0.90]$ (0.70 base) | **Unverifiable** | Placeholder assumption | Audit repeat counts and post-count shelf checks by category |
| Gap persistence $L_c \in [2.5, 7.0]$ days (3.5d base) | **Unverifiable** | Placeholder linked to weekly delivery cadence | Instrument time-to-next-delivery and forced-zero-out latency |
| Substitution (0.30) & basket abandonment (0.05) | **Unverifiable** | Literature prior (Gruen & Corsten 2007) | Estimate via household basket / loyalty panel |
| Loaded store labour rate \$0.35/min (\$21/hr) | **Deliberately simplifying** | Store-cost placeholder | Replace with retailer payroll + benefits rate |
| Historical count labels follow ABC MNAR policy | **Verifiable** (in sim) | Encoded in simulator; real retailer policy requires audit | Measure propensity overlap and run 5% randomized exploration |
| Single-store schedule generalizes to 2,000 stores | **Unverifiable** | Design arithmetic only in `SCALE_AND_ROLLOUT.md` | Multi-store backtest, shadow mode, and controlled canary |
