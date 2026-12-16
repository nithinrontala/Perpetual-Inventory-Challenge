"""Transparent expected-value estimates for count candidates."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from perpetual_inventory.gap_model import RiskCandidate


@dataclass(frozen=True)
class ValueAssumptions:
    phantom_gap_share: float = 0.5
    recovery_probability: float = 0.7
    remaining_impact_days: float = 3.5
    labour_cost_per_minute: float = 0.35
    aisle_setup_minutes: float = 4.0
    daily_capacity_minutes: float = 240.0
    horizon_days: int = 7
    compliance_days: int = 90

    def __post_init__(self) -> None:
        for name, value in (
            ("phantom_gap_share", self.phantom_gap_share),
            ("recovery_probability", self.recovery_probability),
        ):
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        for name, value in (
            ("remaining_impact_days", self.remaining_impact_days),
            ("labour_cost_per_minute", self.labour_cost_per_minute),
            ("aisle_setup_minutes", self.aisle_setup_minutes),
            ("daily_capacity_minutes", self.daily_capacity_minutes),
        ):
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.daily_capacity_minutes <= 0:
            raise ValueError("daily_capacity_minutes must be positive")
        if self.horizon_days < 1 or self.compliance_days < 1:
            raise ValueError("horizon_days and compliance_days must be positive")


@dataclass(frozen=True)
class CountValue:
    sku_id: str
    category: str
    aisle_id: str
    abc_class: str
    count_minutes: float
    demand_prior: float
    unit_margin: float
    gap_probability: float
    days_since_last_count: int
    expected_gross_benefit: float
    item_labour_cost: float
    net_item_value: float


def estimate_count_value(
    candidate: RiskCandidate, assumptions: ValueAssumptions
) -> CountValue:
    """Estimate phantom-gap margin protected, less item labour cost once."""
    numeric_inputs = (
        candidate.count_minutes,
        candidate.demand_prior,
        candidate.unit_margin,
        candidate.gap_probability,
    )
    if any(not math.isfinite(value) for value in numeric_inputs):
        raise ValueError(f"non-finite value input for SKU {candidate.sku_id}")
    if candidate.count_minutes <= 0 or candidate.demand_prior < 0:
        raise ValueError(f"invalid duration or demand for SKU {candidate.sku_id}")
    if candidate.unit_margin < 0 or not 0 <= candidate.gap_probability <= 1:
        raise ValueError(f"invalid margin or probability for SKU {candidate.sku_id}")
    if candidate.days_since_last_count < 0:
        raise ValueError(f"negative count age for SKU {candidate.sku_id}")

    expected_gross_benefit = round(
        candidate.gap_probability
        * assumptions.phantom_gap_share
        * assumptions.recovery_probability
        * assumptions.remaining_impact_days
        * candidate.demand_prior
        * candidate.unit_margin,
        2,
    )
    item_labour_cost = round(
        candidate.count_minutes * assumptions.labour_cost_per_minute, 2
    )
    return CountValue(
        sku_id=candidate.sku_id,
        category=candidate.category,
        aisle_id=candidate.aisle_id,
        abc_class=candidate.abc_class,
        count_minutes=candidate.count_minutes,
        demand_prior=candidate.demand_prior,
        unit_margin=candidate.unit_margin,
        gap_probability=candidate.gap_probability,
        days_since_last_count=candidate.days_since_last_count,
        expected_gross_benefit=expected_gross_benefit,
        item_labour_cost=item_labour_cost,
        net_item_value=round(expected_gross_benefit - item_labour_cost, 2),
    )


def estimate_all_count_values(
    candidates: Iterable[RiskCandidate], assumptions: ValueAssumptions
) -> list[CountValue]:
    return [estimate_count_value(candidate, assumptions) for candidate in candidates]
