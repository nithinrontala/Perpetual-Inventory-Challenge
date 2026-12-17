"""Seeded, small-scale simulator for the perpetual inventory challenge."""

from __future__ import annotations

import csv
import math
import random
import statistics
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterator

from perpetual_inventory.m5 import M5Series, load_m5_series


@dataclass(frozen=True)
class Category:
    name: str
    target_skus: int
    demand_mean: float
    base_price: float
    theft_probability: float
    spoilage_probability: float


CATEGORIES = (
    Category("Fresh Produce", 120, 1.3, 2.49, 0.002, 0.025),
    Category("Dairy & Eggs", 90, 1.8, 3.49, 0.002, 0.012),
    Category("Meat & Seafood", 110, 0.8, 8.99, 0.003, 0.012),
    Category("Bakery", 70, 1.1, 3.99, 0.002, 0.020),
    Category("Frozen", 150, 0.6, 5.49, 0.002, 0.002),
    Category("Packaged Grocery", 400, 0.9, 3.49, 0.002, 0.001),
    Category("Beverages", 180, 1.0, 4.49, 0.003, 0.001),
    Category("Snacks & Confectionery", 160, 1.2, 3.49, 0.012, 0.001),
    Category("Household & Cleaning", 140, 0.5, 7.99, 0.003, 0.001),
    Category("Health & Beauty", 180, 0.6, 9.99, 0.018, 0.001),
)

OBSERVED_COLUMNS = (
    "store_id",
    "sku_id",
    "date",
    "demand_source",
    "demand_source_category",
    "demand_source_date",
    "category",
    "aisle_id",
    "abc_class",
    "day_of_week",
    "week_of_year",
    "is_weekend",
    "unit_price",
    "unit_margin",
    "avg_daily_demand_prior",
    "promo_flag",
    "ad_flag",
    "display_flag",
    "weather_index",
    "receipt_units_recorded",
    "return_units_recorded",
    "transfer_units_recorded",
    "ecommerce_pick_units_recorded",
    "pos_sales_units",
    "pos_mis_scan_flag",
    "wrong_plu_flag",
    "negative_on_hand",
    "forced_zero_out",
    "forced_zero_out_units",
    "shrink_regime_active",
    "receiving_regime_active",
    "book_on_hand_pre_count",
    "cycle_count_event",
    "count_adjustment_units",
    "book_on_hand_end",
    "count_minutes",
)

TRUTH_COLUMNS = (
    "store_id",
    "sku_id",
    "date",
    "demand_source",
    "true_demand_units",
    "true_sales_units",
    "actual_receipt_units",
    "actual_return_units",
    "actual_transfer_units",
    "actual_ecommerce_pick_units",
    "theft_units",
    "spoilage_units",
    "misplaced_stock",
    "negative_book_before_zero_out",
    "forced_zero_out_units",
    "true_on_hand_pre_count",
    "gap_units_pre_count",
    "material_gap_oracle",
    "gap_label_at_count",
    "signed_gap_label_at_count",
)


@dataclass(frozen=True)
class SimulationConfig:
    seed: int = 42
    store_id: str = "STORE_0001"
    start_date: date = date(2024, 1, 1)
    weeks: int = 2
    simulation_days: int | None = None
    sku_count: int = 20
    material_gap_units: int = 2
    material_gap_value: float = 10.0
    theft_rate_multiplier: float = 0.15
    spoilage_rate_multiplier: float = 0.15
    receiving_error_probability: float = 0.008
    mis_scan_probability: float = 0.003
    dsd_receipt_probability: float = 0.003
    misplaced_probability: float = 0.003
    promotion_probability: float = 0.08
    ad_probability: float = 0.06
    display_probability: float = 0.08
    return_probability: float = 0.005
    return_error_probability: float = 0.25
    transfer_probability: float = 0.003
    transfer_error_probability: float = 0.25
    ecommerce_pick_probability: float = 0.003
    ecommerce_pick_error_probability: float = 0.25
    forced_zero_out_probability: float = 0.5
    shrink_regime_day: int | None = 400
    shrink_regime_multiplier: float = 3.0
    receiving_regime_day: int | None = 550
    receiving_error_probability_after_regime: float = 0.02
    demand_source_csv: str | None = None
    demand_source_store: str = "CA_1"
    demand_warmup_days: int = 365

    def __post_init__(self) -> None:
        if self.weeks < 1:
            raise ValueError("weeks must be at least 1")
        if self.simulation_days is not None and self.simulation_days < 1:
            raise ValueError("simulation_days must be at least 1")
        if not 1 <= self.sku_count <= sum(category.target_skus for category in CATEGORIES):
            raise ValueError("sku_count must be between 1 and 1600")
        if self.material_gap_units < 1:
            raise ValueError("material_gap_units must be at least 1")
        if self.material_gap_value < 0:
            raise ValueError("material_gap_value cannot be negative")
        if self.demand_warmup_days < 1:
            raise ValueError("demand_warmup_days must be at least 1")
        if self.demand_source_csv is not None and not self.demand_source_store:
            raise ValueError("demand_source_store cannot be empty")
        if self.theft_rate_multiplier < 0 or self.spoilage_rate_multiplier < 0:
            raise ValueError("event rate multipliers cannot be negative")
        probabilities = (
            self.receiving_error_probability,
            self.mis_scan_probability,
            self.dsd_receipt_probability,
            self.misplaced_probability,
            self.promotion_probability,
            self.ad_probability,
            self.display_probability,
            self.return_probability,
            self.return_error_probability,
            self.transfer_probability,
            self.transfer_error_probability,
            self.ecommerce_pick_probability,
            self.ecommerce_pick_error_probability,
            self.forced_zero_out_probability,
            self.receiving_error_probability_after_regime,
        )
        if any(not 0 <= probability <= 1 for probability in probabilities):
            raise ValueError("event probabilities must be between 0 and 1")
        if self.shrink_regime_day is not None and self.shrink_regime_day < 1:
            raise ValueError("shrink_regime_day must be at least 1")
        if self.receiving_regime_day is not None and self.receiving_regime_day < 1:
            raise ValueError("receiving_regime_day must be at least 1")
        if self.shrink_regime_multiplier < 0:
            raise ValueError("shrink_regime_multiplier cannot be negative")

    @property
    def day_count(self) -> int:
        return self.simulation_days if self.simulation_days is not None else self.weeks * 7


@dataclass
class SKU:
    sku_id: str
    category: Category
    category_ordinal: int
    aisle_id: str
    demand_mean: float
    unit_price: float
    case_pack: int
    count_minutes: float
    true_on_hand: int
    book_on_hand: int
    demand_series: tuple[int, ...] | None = None
    demand_source_category: str | None = None
    demand_source_dates: tuple[date, ...] | None = None
    abc_class: str = "C"


def _category_sequence(sku_count: int) -> list[tuple[Category, int]]:
    selected: list[tuple[Category, int]] = []
    max_skus = max(category.target_skus for category in CATEGORIES)
    for ordinal in range(max_skus):
        for category in CATEGORIES:
            if ordinal < category.target_skus and len(selected) < sku_count:
                selected.append((category, ordinal))
        if len(selected) == sku_count:
            break
    return selected


def _make_skus(
    config: SimulationConfig,
    rng: random.Random,
    demand_series: list[M5Series] | None = None,
) -> list[SKU]:
    skus: list[SKU] = []
    if demand_series is not None:
        if len(demand_series) != config.sku_count:
            raise ValueError(
                f"M5 source returned {len(demand_series)} SKUs; "
                f"expected {config.sku_count}"
            )
        random.Random(config.seed).shuffle(demand_series)

    for index, (category, category_ordinal) in enumerate(
        _category_sequence(config.sku_count)
    ):
        source = None if demand_series is None else demand_series[index]
        if source is None:
            demand_mean = category.demand_mean * rng.uniform(0.55, 1.45)
            sku_id = f"SKU_{index + 1:04d}"
            historical_demand = None
            source_category = None
            source_dates = None
        else:
            historical_demand = source.sales_units
            demand_mean = statistics.fmean(
                historical_demand[: config.demand_warmup_days]
            )
            sku_id = f"M5_{source.store_id}_{source.sku_id}"
            source_category = source.category
            source_dates = source.dates
        unit_price = category.base_price * rng.uniform(0.85, 1.15)
        case_pack = rng.choice((6, 12, 24))
        count_minutes = rng.uniform(0.8, 3.5)
        initial_stock = max(3, round(demand_mean * 10))
        skus.append(
            SKU(
                sku_id=sku_id,
                category=category,
                category_ordinal=category_ordinal,
                aisle_id=f"A{index // 40 + 1:02d}",
                demand_mean=demand_mean,
                unit_price=unit_price,
                case_pack=case_pack,
                count_minutes=count_minutes,
                true_on_hand=initial_stock,
                book_on_hand=initial_stock,
                demand_series=historical_demand,
                demand_source_category=source_category,
                demand_source_dates=source_dates,
            )
        )

    ranked = sorted(skus, key=lambda sku: sku.demand_mean, reverse=True)
    a_cutoff = max(1, math.ceil(len(ranked) * 0.20))
    b_cutoff = max(a_cutoff, math.ceil(len(ranked) * 0.50))
    for rank, sku in enumerate(ranked):
        sku.abc_class = "A" if rank < a_cutoff else "B" if rank < b_cutoff else "C"
    return skus


def _poisson(rng: random.Random, rate: float) -> int:
    """Draw a Poisson variate with Knuth's algorithm; simulator rates are small."""
    limit = math.exp(-rate)
    product = 1.0
    count = 0
    while product > limit:
        count += 1
        product *= rng.random()
    return count - 1


def _is_material_gap(gap: int, unit_price: float, config: SimulationConfig) -> bool:
    return (
        abs(gap) >= config.material_gap_units
        or abs(gap) * unit_price >= config.material_gap_value
    )


def iter_panel(
    config: SimulationConfig,
) -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
    """Yield post-close observable rows paired with isolated simulator truth."""
    rng = random.Random(config.seed)
    demand_series = None
    if config.demand_source_csv is not None:
        demand_series = load_m5_series(
            Path(config.demand_source_csv),
            store_id=config.demand_source_store,
            max_skus=config.sku_count,
            history_days=config.demand_warmup_days + config.day_count,
            seed=config.seed,
        )
    skus = _make_skus(config, rng, demand_series)

    for day_index in range(config.day_count):
        current_date = config.start_date + timedelta(days=day_index)
        date_text = current_date.isoformat()
        seasonal_weather = math.sin((current_date.timetuple().tm_yday / 365.0) * math.tau)
        weather_index = seasonal_weather + rng.gauss(0.0, 0.35)
        day_of_week = current_date.weekday()
        week_of_year = current_date.isocalendar().week
        is_weekend = int(day_of_week >= 5)

        for sku_index, sku in enumerate(skus):
            shrink_regime_active = int(
                sku.category.name == "Health & Beauty"
                and config.shrink_regime_day is not None
                and day_index + 1 >= config.shrink_regime_day
            )
            receiving_regime_active = int(
                config.receiving_regime_day is not None
                and day_index + 1 >= config.receiving_regime_day
            )
            actual_receipt = 0
            recorded_receipt = 0
            if day_index % 7 == 0:
                target_stock = round(sku.demand_mean * 7 + 4)
                actual_receipt = max(0, target_stock - sku.true_on_hand)
                recorded_receipt = actual_receipt
                receiving_error_probability = (
                    config.receiving_error_probability_after_regime
                    if receiving_regime_active
                    else config.receiving_error_probability
                )
                if (
                    actual_receipt
                    and rng.random() < receiving_error_probability
                ):
                    recorded_receipt = max(
                        0, actual_receipt + rng.choice((-sku.case_pack, sku.case_pack))
                    )

            if (
                sku.category.name == "Beverages"
                and rng.random() < config.dsd_receipt_probability
            ):
                actual_receipt += sku.case_pack

            sku.true_on_hand += actual_receipt
            sku.book_on_hand += recorded_receipt

            actual_return = 0
            recorded_return = 0
            if rng.random() < config.return_probability:
                actual_return = rng.randint(1, 3)
                recorded_return = actual_return
                if rng.random() < config.return_error_probability:
                    recorded_return = max(0, actual_return + rng.choice((-1, 1)))

            actual_transfer = 0
            recorded_transfer = 0
            if rng.random() < config.transfer_probability:
                direction = rng.choice((-1, 1))
                quantity = rng.randint(1, 4)
                actual_transfer = (
                    direction * min(quantity, sku.true_on_hand)
                    if direction < 0
                    else quantity
                )
                recorded_transfer = actual_transfer
                if rng.random() < config.transfer_error_probability:
                    recorded_transfer += rng.choice((-1, 1))

            sku.true_on_hand += actual_return + actual_transfer
            sku.book_on_hand += recorded_return + recorded_transfer

            theft_probability = min(
                1.0,
                sku.category.theft_probability
                * config.theft_rate_multiplier
                * (
                    config.shrink_regime_multiplier
                    if shrink_regime_active
                    else 1.0
                ),
            )
            theft_units = 0
            if sku.true_on_hand > 0 and rng.random() < theft_probability:
                theft_units = min(sku.true_on_hand, rng.randint(3, 8))
                sku.true_on_hand -= theft_units

            spoilage_units = 0
            spoilage_probability = min(
                1.0,
                sku.category.spoilage_probability
                * config.spoilage_rate_multiplier
                * max(0.25, 1.0 + 0.5 * weather_index),
            )
            if sku.true_on_hand > 0 and rng.random() < spoilage_probability:
                spoilage_units = 1
                sku.true_on_hand -= spoilage_units

            promo_flag = int(rng.random() < config.promotion_probability)
            ad_flag = int(rng.random() < config.ad_probability)
            display_flag = int(rng.random() < config.display_probability)
            source_day_index = config.demand_warmup_days + day_index
            if sku.demand_series is None:
                demand_multiplier = (
                    (1.25 if promo_flag else 1.0)
                    * (1.2 if ad_flag else 1.0)
                    * (1.3 if display_flag else 1.0)
                )
                true_demand = _poisson(rng, sku.demand_mean * demand_multiplier)
                demand_source = "synthetic_poisson"
                demand_source_date = None
            else:
                true_demand = sku.demand_series[source_day_index]
                demand_source = "m5_observed_sales_proxy"
                if sku.demand_source_dates is None:
                    raise ValueError(f"missing M5 dates for SKU {sku.sku_id}")
                demand_source_date = sku.demand_source_dates[source_day_index].isoformat()
            misplaced = int(rng.random() < config.misplaced_probability)
            shelf_available = 0 if misplaced else sku.true_on_hand
            true_sales = min(true_demand, shelf_available)

            pos_sales = true_sales
            mis_scan_probability = min(
                1.0,
                config.mis_scan_probability
                * (2.0 if sku.category.name == "Fresh Produce" else 1.0),
            )
            pos_mis_scan_flag = int(
                true_sales > 0 and rng.random() < mis_scan_probability
            )
            wrong_plu_flag = 0
            if pos_mis_scan_flag:
                pos_sales = max(0, true_sales + rng.choice((-1, 1)))
                if sku.category.name == "Fresh Produce":
                    wrong_plu_flag = int(rng.random() < 0.5)

            sku.true_on_hand -= true_sales
            sku.book_on_hand -= pos_sales

            actual_ecommerce_pick = 0
            recorded_ecommerce_pick = 0
            if rng.random() < config.ecommerce_pick_probability:
                actual_ecommerce_pick = min(
                    sku.true_on_hand, rng.randint(1, 2)
                )
                recorded_ecommerce_pick = actual_ecommerce_pick
                if rng.random() < config.ecommerce_pick_error_probability:
                    recorded_ecommerce_pick = max(
                        0, actual_ecommerce_pick + rng.choice((-1, 1))
                    )
                sku.true_on_hand -= actual_ecommerce_pick
                sku.book_on_hand -= recorded_ecommerce_pick

            negative_book_before_zero_out = int(sku.book_on_hand < 0)
            forced_zero_out_units = 0
            forced_zero_out = int(
                negative_book_before_zero_out
                and rng.random() < config.forced_zero_out_probability
            )
            if forced_zero_out:
                forced_zero_out_units = -sku.book_on_hand
                sku.book_on_hand = 0

            unit_price = sku.unit_price * (0.9 if promo_flag else 1.0)
            book_pre_count = sku.book_on_hand
            true_pre_count = sku.true_on_hand
            gap_pre_count = book_pre_count - true_pre_count

            interval = {"A": 30, "B": 60, "C": 90}[sku.abc_class]
            count_event = int((day_index + sku_index) % interval == 0)
            count_adjustment: int | None = None
            gap_label: int | None = None
            signed_gap_label: int | None = None
            if count_event:
                count_adjustment = true_pre_count - book_pre_count
                gap_label = int(_is_material_gap(gap_pre_count, unit_price, config))
                signed_gap_label = gap_pre_count
                sku.book_on_hand = true_pre_count

            observed_row = {
                "store_id": config.store_id,
                "sku_id": sku.sku_id,
                "date": date_text,
                "demand_source": demand_source,
                "demand_source_category": sku.demand_source_category,
                "demand_source_date": demand_source_date,
                "category": sku.category.name,
                "aisle_id": sku.aisle_id,
                "abc_class": sku.abc_class,
                "day_of_week": day_of_week,
                "week_of_year": week_of_year,
                "is_weekend": is_weekend,
                "unit_price": round(unit_price, 2),
                "unit_margin": round(unit_price * 0.30, 2),
                "avg_daily_demand_prior": round(sku.demand_mean, 4),
                "promo_flag": promo_flag,
                "ad_flag": ad_flag,
                "display_flag": display_flag,
                "weather_index": round(weather_index, 4),
                "receipt_units_recorded": recorded_receipt,
                "return_units_recorded": recorded_return,
                "transfer_units_recorded": recorded_transfer,
                "ecommerce_pick_units_recorded": recorded_ecommerce_pick,
                "pos_sales_units": pos_sales,
                "pos_mis_scan_flag": pos_mis_scan_flag,
                "wrong_plu_flag": wrong_plu_flag,
                "negative_on_hand": negative_book_before_zero_out,
                "forced_zero_out": forced_zero_out,
                "forced_zero_out_units": forced_zero_out_units,
                "shrink_regime_active": shrink_regime_active,
                "receiving_regime_active": receiving_regime_active,
                "book_on_hand_pre_count": book_pre_count,
                "cycle_count_event": count_event,
                "count_adjustment_units": count_adjustment,
                "book_on_hand_end": sku.book_on_hand,
                "count_minutes": round(sku.count_minutes, 2),
            }
            truth_row = {
                "store_id": config.store_id,
                "sku_id": sku.sku_id,
                "date": date_text,
                "demand_source": demand_source,
                "true_demand_units": true_demand,
                "true_sales_units": true_sales,
                "actual_receipt_units": actual_receipt,
                "actual_return_units": actual_return,
                "actual_transfer_units": actual_transfer,
                "actual_ecommerce_pick_units": actual_ecommerce_pick,
                "theft_units": theft_units,
                "spoilage_units": spoilage_units,
                "misplaced_stock": misplaced,
                "negative_book_before_zero_out": negative_book_before_zero_out,
                "forced_zero_out_units": forced_zero_out_units,
                "true_on_hand_pre_count": true_pre_count,
                "gap_units_pre_count": gap_pre_count,
                "material_gap_oracle": int(
                    _is_material_gap(gap_pre_count, unit_price, config)
                ),
                "gap_label_at_count": gap_label,
                "signed_gap_label_at_count": signed_gap_label,
            }
            yield observed_row, truth_row


def generate_panel(
    config: SimulationConfig,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Materialize a small panel for tests and interactive exploration."""
    pairs = list(iter_panel(config))
    return [pair[0] for pair in pairs], [pair[1] for pair in pairs]


def write_panel(config: SimulationConfig, output_dir: Path) -> tuple[Path, Path]:
    observed_path = output_dir / "observed.csv"
    truth_path = output_dir / "truth.csv"
    observed_path.parent.mkdir(parents=True, exist_ok=True)
    truth_path.parent.mkdir(parents=True, exist_ok=True)
    with (
        observed_path.open("w", newline="", encoding="utf-8") as observed_file,
        truth_path.open("w", newline="", encoding="utf-8") as truth_file,
    ):
        observed_writer = csv.DictWriter(
            observed_file, fieldnames=OBSERVED_COLUMNS, lineterminator="\n"
        )
        truth_writer = csv.DictWriter(
            truth_file, fieldnames=TRUTH_COLUMNS, lineterminator="\n"
        )
        observed_writer.writeheader()
        truth_writer.writeheader()
        for observed_row, truth_row in iter_panel(config):
            observed_writer.writerow(observed_row)
            truth_writer.writerow(truth_row)
    return observed_path, truth_path
