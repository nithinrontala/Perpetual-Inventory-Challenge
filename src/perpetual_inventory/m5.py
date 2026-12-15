"""M5 sales-history reader and compact daily-panel exporter."""

from __future__ import annotations

import csv
import random
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Iterator


M5_START_DATE = date(2011, 1, 29)
_DAY_COLUMN = re.compile(r"d_(\d+)$")


@dataclass(frozen=True)
class M5Series:
    store_id: str
    sku_id: str
    category: str
    dates: tuple[date, ...]
    sales_units: tuple[int, ...]


def _read_header(path: Path) -> tuple[list[str], list[tuple[int, int]]]:
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.reader(file)
        try:
            header = next(reader)
        except StopIteration as error:
            raise ValueError(f"{path} is empty; expected M5 sales CSV") from error

    day_columns: list[tuple[int, int]] = []
    for column_index, name in enumerate(header):
        match = _DAY_COLUMN.fullmatch(name)
        if match:
            day_columns.append((column_index, int(match.group(1))))
    if not day_columns:
        raise ValueError("M5 sales CSV has no d_<n> day columns")
    day_columns.sort(key=lambda item: item[1])
    day_numbers = [number for _, number in day_columns]
    if day_numbers != list(range(1, len(day_numbers) + 1)):
        raise ValueError("M5 day columns must be contiguous and start at d_1")

    required = {"item_id", "cat_id", "store_id"}
    missing = required.difference(header)
    if missing:
        raise ValueError(f"M5 sales CSV is missing columns: {', '.join(sorted(missing))}")
    return header, day_columns


def _column_indexes(header: list[str]) -> tuple[int, int, int]:
    return (
        header.index("item_id"),
        header.index("cat_id"),
        header.index("store_id"),
    )


def _category_quotas(category_counts: dict[str, int], sample_size: int) -> dict[str, int]:
    total = sum(category_counts.values())
    if sample_size > total:
        raise ValueError(
            f"requested {sample_size} SKUs, but the selected store has only {total}"
        )

    exact = {
        category: sample_size * count / total
        for category, count in category_counts.items()
    }
    quotas = {category: int(value) for category, value in exact.items()}
    remaining = sample_size - sum(quotas.values())
    order = sorted(
        category_counts,
        key=lambda category: (exact[category] - quotas[category], category),
        reverse=True,
    )
    for category in order[:remaining]:
        quotas[category] += 1
    return quotas


def load_m5_series(
    path: Path,
    *,
    store_id: str = "CA_1",
    max_skus: int = 1600,
    history_days: int = 728,
    seed: int = 42,
) -> list[M5Series]:
    """Load a deterministic, category-stratified sample from M5's wide sales file."""
    if max_skus < 1:
        raise ValueError("max_skus must be at least 1")
    if history_days < 1:
        raise ValueError("history_days must be at least 1")

    header, day_columns = _read_header(path)
    if history_days > len(day_columns):
        raise ValueError(
            f"requested {history_days} days, but the file contains {len(day_columns)}"
        )
    item_index, category_index, store_index = _column_indexes(header)
    selected_day_columns = day_columns[-history_days:]

    category_counts: dict[str, int] = {}
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.reader(file)
        next(reader)
        for row in reader:
            if len(row) != len(header):
                raise ValueError("M5 row length does not match the CSV header")
            if row[store_index] == store_id:
                category = row[category_index]
                category_counts[category] = category_counts.get(category, 0) + 1

    available = sum(category_counts.values())
    if available == 0:
        raise ValueError(f"no rows found for M5 store {store_id!r}")
    sample_size = min(max_skus, available)
    quotas = _category_quotas(category_counts, sample_size)

    rng = random.Random(seed)
    selected_by_category: dict[str, list[M5Series]] = {
        category: [] for category in quotas
    }
    seen_by_category = {category: 0 for category in quotas}
    dates = tuple(
        M5_START_DATE + timedelta(days=day_number - 1)
        for _, day_number in selected_day_columns
    )
    selected_indexes = [column_index for column_index, _ in selected_day_columns]

    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.reader(file)
        next(reader)
        for row in reader:
            if row[store_index] != store_id:
                continue
            category = row[category_index]
            quota = quotas[category]
            if quota == 0:
                continue
            seen_by_category[category] += 1
            selected = selected_by_category[category]
            if len(selected) == quota:
                # Reservoir sampling keeps every SKU equally likely to be selected.
                replacement_index = rng.randrange(seen_by_category[category])
                if replacement_index >= quota:
                    continue
            else:
                replacement_index = len(selected)

            item = M5Series(
                store_id=store_id,
                sku_id=row[item_index],
                category=category,
                dates=dates,
                sales_units=tuple(int(row[index]) for index in selected_indexes),
            )
            if replacement_index == len(selected):
                selected.append(item)
            else:
                selected[replacement_index] = item

    series = [
        item
        for category_series in selected_by_category.values()
        for item in category_series
    ]
    return sorted(series, key=lambda item: (item.category, item.sku_id))


def iter_m5_panel(series: list[M5Series]) -> Iterator[dict[str, str | int]]:
    """Yield long-form observed-sales rows; these are not verified unconstrained demand."""
    for item in series:
        for day, sales_units in zip(item.dates, item.sales_units):
            yield {
                "store_id": item.store_id,
                "sku_id": item.sku_id,
                "category": item.category,
                "date": day.isoformat(),
                "sales_units": sales_units,
            }


def write_m5_panel(path: Path, series: list[M5Series]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = ("store_id", "sku_id", "category", "date", "sales_units")
    row_count = 0
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in iter_m5_panel(series):
            writer.writerow(row)
            row_count += 1
    return row_count
