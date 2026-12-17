# Data dictionary

## Generated files

The simulator writes two CSVs:

- `observed.csv`: model-eligible fields and count-process information.
- `truth.csv`: simulated state and evaluation labels. Keep this out of model features.

Join the files on `(store_id, sku_id, date)`. Rows represent one store-SKU-day. The bundled demo is intentionally small; it is not representative evidence.
In M5-backed mode, `true_demand_units` in the truth file is the injected observed-sales proxy, not verified latent M5 demand; source metadata identifies that mode.
Panel dimensions, thresholds, seed, event probabilities, and regime dates are set in `configs/simulator.json`; event probabilities can be set to zero for ablation tests. `weeks` generates seven days per week; `simulation_days` (CLI `--days`) overrides it to support the assignment's exact 730 daily observations. Regimes default to an HBA shrink-rate increase from day 400 and a receiving-error change from day 550 (one-based simulation days). The fixed-seed material-gap rate must be re-measured after event changes; any tuning against the challenge's rough 3–8% SKU-day range is a simulation calibration target, not a rate estimated from retail data. Theft uses compound 3–8 unit events (capped by available stock), returns and transfers can be mis-recorded, e-commerce picks can be under/over-posted, and spoilage probability varies with simulated weather. Synthetic mode uses category-specific demand and event propensities as prototype constants. Optional M5-backed mode uses a pre-simulation sales-history window for the SKU demand prior and injects following M5 recorded sales as the simulator's demand input. Its M5 source dates are retained separately from the simulator's configured dates.

### `observed.csv`

| Column | Type | Meaning | Available to model? |
|---|---|---|---|
| `store_id` | string | Store identifier (`STORE_0001` by default) | Yes |
| `sku_id` | string | Stable simulated SKU identifier | Yes |
| `date` | ISO date | Retail trading date | Yes |
| `demand_source` | string | `synthetic_poisson` or `m5_observed_sales_proxy` | Provenance only; not a predictor |
| `demand_source_category` | string or blank | Source M5 category; blank for synthetic demand | Provenance only; not a predictor |
| `demand_source_date` | ISO date or blank | M5 calendar date mapped to this simulated day; blank for synthetic demand | Provenance only; not a predictor |
| `category` | string | Challenge category assigned by simulator | Yes; synthetic metadata |
| `aisle_id` | string | Simulated aisle assignment | Yes; synthetic metadata |
| `abc_class` | string | A/B/C class from simulated average demand ranking | Yes |
| `unit_price` | float | Selling price for the day, including simulated promotion | Yes |
| `unit_margin` | float | Simulated unit margin (30% of that day's selling price) | Yes; synthetic |
| `day_of_week`, `week_of_year`, `is_weekend` | integer | Calendar fields derived from simulator date | Yes |
| `avg_daily_demand_prior` | float | SKU demand-rate prior; synthetic draw in synthetic mode, pre-simulation M5 mean in M5-backed mode | Yes; M5 prior uses warm-up days only |
| `promo_flag` | integer | Whether a simulated promotion is active | Yes |
| `ad_flag`, `display_flag` | integer | Simulated advertising and off-planogram display indicators | Yes; synthetic |
| `weather_index` | float | Simulated standardized weather covariate | Yes |
| `receipt_units_recorded` | integer | Receipt quantity posted to the book | Yes |
| `return_units_recorded` | integer | Returns posted to the book | Yes |
| `transfer_units_recorded` | signed integer | Transfer quantity posted to the book; positive is in, negative is out | Yes |
| `ecommerce_pick_units_recorded` | integer | E-commerce picks posted as sales outflow | Yes |
| `pos_sales_units` | integer | Sales quantity recorded by POS; may contain a simulated scan error | Yes |
| `pos_mis_scan_flag`, `wrong_plu_flag` | integer | Simulated scan error; wrong-PLU errors are produce-heavy | Yes; event signal is synthetic |
| `negative_on_hand` | integer | Whether the book balance went negative before any forced zero-out | Yes |
| `forced_zero_out`, `forced_zero_out_units` | integer | Whether and how many units were posted to reset a negative book balance to zero | Yes |
| `shrink_regime_active`, `receiving_regime_active` | integer | Scenario regime flags for the HBA shrink wave and receiving-process change | Scenario diagnostics; excluded from current model features |
| `book_on_hand_pre_count` | integer | Ledger on-hand after the day's recorded events, before any count adjustment | Yes after close; use only for predictions after close |
| `cycle_count_event` | integer | Whether the simulated legacy policy counted this SKU today | Yes |
| `count_adjustment_units` | integer or blank | Adjustment posted after a count; blank if no count | Yes after count; should not be used to predict the pre-count gap for this same event |
| `book_on_hand_end` | integer | Book on-hand after any count adjustment | Yes after close; post-treatment when a count occurred |
| `count_minutes` | float | Simulated time to count the SKU | Yes |

### `truth.csv`

| Column | Type | Meaning | Allowed use |
|---|---|---|---|
| `store_id`, `sku_id`, `date` | string/date | Join keys | Join only for evaluation/label creation |
| `demand_source` | string | Demand input provenance, matching `observed.csv` | Provenance; use to scope evaluation |
| `true_demand_units` | integer | Latent demand in synthetic mode; injected M5 observed sales in M5-backed mode | Simulator validation only; M5 values are not verified unconstrained demand |
| `true_sales_units` | integer | Latent fulfilled unit sales | Simulator validation |
| `actual_receipt_units` | integer | Physical receipt, including off-system receipt | Simulator validation |
| `actual_return_units` | integer | Physical customer returns returned to inventory | Simulator validation |
| `actual_transfer_units` | signed integer | Physical transfer quantity; positive is in, negative is out | Simulator validation |
| `actual_ecommerce_pick_units` | integer | Physical units removed for e-commerce orders | Simulator validation |
| `theft_units` | integer | Unrecorded units removed by simulated theft | Simulator validation |
| `spoilage_units` | integer | Unrecorded units removed by simulated spoilage | Simulator validation |
| `misplaced_stock` | integer | Whether stock was temporarily unavailable to the shelf | Simulator validation |
| `negative_book_before_zero_out` | integer | Whether the ledger went negative before a forced reset | Simulator validation |
| `forced_zero_out_units` | integer | Quantity added to reset a negative ledger balance to zero | Simulator validation |
| `true_on_hand_pre_count` | integer | Physical on-hand at close before a count adjustment | Oracle evaluation only |
| `gap_units_pre_count` | integer | `book_on_hand_pre_count - true_on_hand_pre_count` | Oracle evaluation only |
| `material_gap_oracle` | integer | Material-gap target on every day using the configured thresholds | Oracle evaluation only |
| `gap_label_at_count` | integer or blank | Material-gap label observed only when a cycle count occurs | Training/evaluation label; blank on uncounted days |
| `signed_gap_label_at_count` | integer or blank | Signed gap observed only when a cycle count occurs | Training/evaluation label; blank on uncounted days |

`material_gap_oracle` uses the prototype rule `abs(gap) >= 2 units OR abs(gap) * unit_price >= $10`. The policy-generated count labels are deliberately selective and must not be interpreted as a random sample.

## Feature timing

Rows are written after close of each date. `book_on_hand_pre_count` and transaction fields for date `t` may be used to score dates after `t`; they must not be treated as known before those transactions occur. A count-event row contains both the pre-count state and post-count adjustment. For a pre-count prediction, do not train on the same row's count adjustment or post-count book value.

The Day 3 gap-risk baseline predicts the next day's pre-count label from the preceding day's close. Its features use that prior day's pre-count book balance, recorded sales and receipts, item metadata, trailing sales, zero streak, and earlier count history. It does not use target-day observations, `cycle_count_event`, the target row's count adjustment, `book_on_hand_end`, or any truth-file column as a predictor. Training uses `gap_label_at_count` only where a count occurred; `material_gap_oracle` is reserved for separate simulator evaluation.

## Day 4 count-plan output

`reports/day4_count_plan.csv` is the selected seven-day schedule. Each row is one planned SKU count:

| Column | Meaning |
|---|---|
| `date` | Scheduled plan date |
| `sku_id`, `aisle_id`, `category`, `abc_class` | Simulated item and location metadata |
| `gap_probability` | Day 3 model probability, held constant as the item's risk input for the plan |
| `expected_gross_benefit` | Assumption-driven expected phantom-gap margin protected |
| `item_labour_cost` | Count minutes multiplied by the configured loaded labour rate |
| `net_item_value` | Expected gross benefit less item labour cost; setup labour is accounted separately |
| `count_minutes` | Simulated item count duration |
| `days_since_last_count` | Age at the start of the planning horizon |
| `compliance_required` | Whether the item must be counted within the seven-day horizon to meet the 90-day interval |

This is a simulated decision artifact. It is not a store-issued plan, has no associate assignment, and its dollar estimates are not measured retailer ROI.

## M5-backed simulator input

The optional `--demand-source-csv` argument reads M5's wide sales file directly. It samples SKUs deterministically and by source category. `demand_warmup_days` (365 by default) provides the prior-period sales used to calculate `avg_daily_demand_prior`; only later days are injected into the simulation, so no simulation-period sales enter that prior. The output's simulator date is not overwritten by M5 dates; `demand_source_date` records the M5 date used for that row.

M5 sales may already be censored by real availability, which M5 does not report. In this experiment, those sales are used as a demand-path proxy and the simulator applies its own inventory availability on top. Consequently, this mode tests pipeline behavior under an M5-shaped sales sequence; it does not reconstruct M5 latent demand, estimate real stockouts, or validate real-store gap risk. The synthetic challenge category, price, aisle, count duration, weather, promotions, ad/display flags, and event mechanisms remain simulated.

## Current prototype limitations

The default demo demand process remains synthetic. M5-backed mode grounds the input sequence and pre-period prior, but not availability or inventory truth. Mechanisms are simplified: wrong-PLU effects are represented as a produce-heavy per-SKU POS mis-scan, and returns, transfers, e-commerce picks, and forced zero-outs do not model retailer-specific workflows. A real challenge category mix is assigned as synthetic metadata. Do not make real-world accuracy or performance claims from either mode.

## Imported M5 panel

`data/m5_ca1_daily.csv` is created from M5 `sales_train_validation.csv` by the import command. It contains one row per selected SKU-day:

| Column | Type | Meaning | Limitation |
|---|---|---|---|
| `store_id` | string | M5 store, such as `CA_1` | Public dataset identifier |
| `sku_id` | string | M5 item identifier | Not the challenge's simulated SKU |
| `category` | string | M5 `cat_id` | M5 has three broad categories, not the challenge's ten |
| `date` | ISO date | Date reconstructed from M5 day index | Daily |
| `sales_units` | integer | Recorded unit sales in M5 | Not verified unconstrained demand; no availability/on-hand field |

The importer selects a deterministic, category-stratified SKU sample. This mapping must not be presented as real challenge category or inventory-gap labels.
