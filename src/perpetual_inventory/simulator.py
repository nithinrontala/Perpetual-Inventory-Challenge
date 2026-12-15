"""Seeded, small-scale simulator for the perpetual inventory challenge."""

from __future__ import annotations

import csv
import math
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterator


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
    "category",
    "aisle_id",
    "abc_class",
    "unit_price",
    "unit_margin",
    "avg_daily_demand_prior",
    "promo_flag",
    "weather_index",
    "receipt_units_recorded",
    "pos_sales_units",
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
    "true_demand_units",
    "true_sales_units",
    "actual_receipt_units",
    "theft_units",
    "spoilage_units",
    "misplaced_stock",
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

    def __post_init__(self) -> None:
        if self.weeks < 1:
            raise ValueError("weeks must be at least 1")
        if not 1 <= self.sku_count <= sum(category.target_skus for category in CATEGORIES):
            raise ValueError("sku_count must be between 1 and 1600")
        if self.material_gap_units < 1:
            raise ValueError("material_gap_units must be at least 1")
        if self.material_gap_value < 0:
            raise ValueError("material_gap_value cannot be negative")
        if self.theft_rate_multiplier < 0 or self.spoilage_rate_multiplier < 0:
            raise ValueError("event rate multipliers cannot be negative")
        probabilities = (
            self.receiving_error_probability,
            self.mis_scan_probability,
            self.dsd_receipt_probability,
            self.misplaced_probability,
            self.promotion_probability,
        )
        if any(not 0 <= probability <= 1 for probability in probabilities):
            raise ValueError("event probabilities must be between 0 and 1")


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


def _make_skus(config: SimulationConfig, rng: random.Random) -> list[SKU]:
    skus: list[SKU] = []
    for index, (category, category_ordinal) in enumerate(_category_sequence(config.sku_count)):
        demand_mean = category.demand_mean * rng.uniform(0.55, 1.45)
        unit_price = category.base_price * rng.uniform(0.85, 1.15)
        case_pack = rng.choice((6, 12, 24))
        count_minutes = rng.uniform(0.8, 3.5)
        initial_stock = max(3, round(demand_mean * 10))
        skus.append(
            SKU(
                sku_id=f"SKU_{index + 1:04d}",
                category=category,
                category_ordinal=category_ordinal,
                aisle_id=f"A{index // 40 + 1:02d}",
                demand_mean=demand_mean,
                unit_price=unit_price,
                case_pack=case_pack,
                count_minutes=count_minutes,
                true_on_hand=initial_stock,
                book_on_hand=initial_stock,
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
    skus = _make_skus(config, rng)

    day_count = config.weeks * 7

    for day_index in range(day_count):
        current_date = config.start_date + timedelta(days=day_index)
        date_text = current_date.isoformat()
        seasonal_weather = math.sin((current_date.timetuple().tm_yday / 365.0) * math.tau)
        weather_index = seasonal_weather + rng.gauss(0.0, 0.35)

        for sku_index, sku in enumerate(skus):
            actual_receipt = 0
            recorded_receipt = 0
            if day_index % 7 == 0:
                target_stock = round(sku.demand_mean * 7 + 4)
                actual_receipt = max(0, target_stock - sku.true_on_hand)
                recorded_receipt = actual_receipt
                if (
                    actual_receipt
                    and rng.random() < config.receiving_error_probability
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

            theft_probability = min(
                1.0, sku.category.theft_probability * config.theft_rate_multiplier
            )
            theft_units = 0
            if sku.true_on_hand > 0 and rng.random() < theft_probability:
                theft_units = min(sku.true_on_hand, rng.randint(1, min(5, sku.true_on_hand)))
                sku.true_on_hand -= theft_units

            spoilage_units = 0
            spoilage_probability = min(
                1.0,
                sku.category.spoilage_probability * config.spoilage_rate_multiplier,
            )
            if sku.true_on_hand > 0 and rng.random() < spoilage_probability:
                spoilage_units = 1
                sku.true_on_hand -= spoilage_units

            true_demand = _poisson(rng, sku.demand_mean)
            misplaced = int(rng.random() < config.misplaced_probability)
            shelf_available = 0 if misplaced else sku.true_on_hand
            true_sales = min(true_demand, shelf_available)

            pos_sales = true_sales
            if true_sales > 0 and rng.random() < config.mis_scan_probability:
                pos_sales = max(0, true_sales + rng.choice((-1, 1)))

            sku.true_on_hand -= true_sales
            sku.book_on_hand -= pos_sales

            promo_flag = int(rng.random() < config.promotion_probability)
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
                "category": sku.category.name,
                "aisle_id": sku.aisle_id,
                "abc_class": sku.abc_class,
                "unit_price": round(unit_price, 2),
                "unit_margin": round(unit_price * 0.30, 2),
                "avg_daily_demand_prior": round(sku.demand_mean, 4),
                "promo_flag": promo_flag,
                "weather_index": round(weather_index, 4),
                "receipt_units_recorded": recorded_receipt,
                "pos_sales_units": pos_sales,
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
                "true_demand_units": true_demand,
                "true_sales_units": true_sales,
                "actual_receipt_units": actual_receipt,
                "theft_units": theft_units,
                "spoilage_units": spoilage_units,
                "misplaced_stock": misplaced,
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
