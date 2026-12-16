# Data dictionary

## Generated files

The simulator writes two CSVs:

- `observed.csv`: model-eligible fields and count-process information.
- `truth.csv`: latent variables and evaluation labels. Keep this out of model features.

Join the files on `(store_id, sku_id, date)`. Rows represent one store-SKU-day. The bundled demo is intentionally small; it is not representative evidence.
Panel dimensions, thresholds, seed, and event probabilities are set in `configs/simulator.json`; event probabilities can be set to zero for ablation tests. The current event settings were reduced to bring the fixed-seed, 104-week simulation's material-gap rate into the challenge's rough 3–8% SKU-day range; this is a simulation calibration target, not a rate estimated from retail data. Category-specific demand and theft/spoilage propensities are prototype constants in the simulator.

### `observed.csv`

| Column | Type | Meaning | Available to model? |
|---|---|---|---|
| `store_id` | string | Store identifier (`STORE_0001` by default) | Yes |
| `sku_id` | string | Stable simulated SKU identifier | Yes |
| `date` | ISO date | Retail trading date | Yes |
| `category` | string | Challenge category assigned by simulator | Yes; synthetic metadata |
| `aisle_id` | string | Simulated aisle assignment | Yes; synthetic metadata |
| `abc_class` | string | A/B/C class from simulated average demand ranking | Yes |
| `unit_price` | float | Selling price for the day, including simulated promotion | Yes |
| `unit_margin` | float | Simulated unit margin (30% of that day's selling price) | Yes; synthetic |
| `avg_daily_demand_prior` | float | SKU demand-rate prior used by simulator | Yes in this synthetic exercise; document as an assumed prior |
| `promo_flag` | integer | Whether a simulated promotion is active | Yes |
| `weather_index` | float | Simulated standardized weather covariate | Yes |
| `receipt_units_recorded` | integer | Receipt quantity posted to the book | Yes |
| `pos_sales_units` | integer | Sales quantity recorded by POS; may contain a simulated scan error | Yes |
| `book_on_hand_pre_count` | integer | Ledger on-hand after the day's recorded events, before any count adjustment | Yes after close; use only for predictions after close |
| `cycle_count_event` | integer | Whether the simulated legacy policy counted this SKU today | Yes |
| `count_adjustment_units` | integer or blank | Adjustment posted after a count; blank if no count | Yes after count; should not be used to predict the pre-count gap for this same event |
| `book_on_hand_end` | integer | Book on-hand after any count adjustment | Yes after close; post-treatment when a count occurred |
| `count_minutes` | float | Simulated time to count the SKU | Yes |

### `truth.csv`

| Column | Type | Meaning | Allowed use |
|---|---|---|---|
| `store_id`, `sku_id`, `date` | string/date | Join keys | Join only for evaluation/label creation |
| `true_demand_units` | integer | Latent unconstrained demand | Simulator validation and oracle analysis |
| `true_sales_units` | integer | Latent fulfilled unit sales | Simulator validation |
| `actual_receipt_units` | integer | Physical receipt, including off-system receipt | Simulator validation |
| `theft_units` | integer | Unrecorded units removed by simulated theft | Simulator validation |
| `spoilage_units` | integer | Unrecorded units removed by simulated spoilage | Simulator validation |
| `misplaced_stock` | integer | Whether stock was temporarily unavailable to the shelf | Simulator validation |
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

## Current prototype limitations

The demo demand process is synthetic. Category mapping, margin, aisle, count duration, weather, promotion, and event rates are simulated. The prototype does not yet model all returns/transfers or a real category mix of 1,600 SKUs. Replace these assumptions with a documented real-demand adapter and calibrated simulator before making performance claims.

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
