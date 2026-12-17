"""Feasible seven-day count plans with ranked, greedy, CP-SAT, and MILP methods."""

from __future__ import annotations

import csv
import random
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Sequence

from perpetual_inventory.value_model import CountValue, ValueAssumptions


@dataclass(frozen=True)
class DaySummary:
    day_number: int
    sku_ids: tuple[str, ...]
    item_minutes: float
    setup_minutes: float
    total_minutes: float
    gross_benefit: float
    item_labour_cost: float
    setup_labour_cost: float
    net_value: float


@dataclass(frozen=True)
class PlanResult:
    method: str
    status: str
    selected: tuple[tuple[str, int], ...]
    objective_value: float | None
    best_bound: float | None
    relative_gap: float | None
    solve_seconds: float
    required_items: int
    required_items_selected: int
    daily: tuple[DaySummary, ...]
    message: str = ""

    @property
    def feasible(self) -> bool:
        return self.status in {"OPTIMAL", "FEASIBLE"}

    @property
    def selected_count(self) -> int:
        return len(self.selected)

    @property
    def net_per_labor_hour(self) -> float | None:
        total_minutes = sum(day.total_minutes for day in self.daily)
        if total_minutes <= 0 or self.objective_value is None:
            return None
        return self.objective_value / (total_minutes / 60.0)


def _due_deadline(item: CountValue, assumptions: ValueAssumptions) -> int | None:
    if item.days_since_last_count + assumptions.horizon_days < assumptions.compliance_days:
        return None
    return max(0, assumptions.compliance_days - 1 - item.days_since_last_count)


def _validate_items(items: Sequence[CountValue], assumptions: ValueAssumptions) -> None:
    if not items:
        raise ValueError("the optimizer needs at least one candidate")
    sku_ids = [item.sku_id for item in items]
    if len(set(sku_ids)) != len(sku_ids):
        raise ValueError("candidate SKU identifiers must be unique")
    if any(not item.aisle_id for item in items):
        raise ValueError("every candidate must have an aisle identifier")
    if any(item.days_since_last_count < 0 for item in items):
        raise ValueError("count age cannot be negative")
    if assumptions.horizon_days < 1:
        raise ValueError("planning horizon must be positive")


def _empty_result(
    method: str,
    status: str,
    items: Sequence[CountValue],
    assumptions: ValueAssumptions,
    elapsed: float,
    message: str,
) -> PlanResult:
    return PlanResult(
        method=method,
        status=status,
        selected=(),
        objective_value=None,
        best_bound=None,
        relative_gap=None,
        solve_seconds=elapsed,
        required_items=sum(
            _due_deadline(item, assumptions) is not None for item in items
        ),
        required_items_selected=0,
        daily=(),
        message=message,
    )


def _make_result(
    method: str,
    status: str,
    selected: Sequence[tuple[str, int]],
    items: Sequence[CountValue],
    assumptions: ValueAssumptions,
    elapsed: float,
    *,
    best_bound: float | None = None,
    relative_gap: float | None = None,
    message: str = "",
) -> PlanResult:
    item_by_sku = {item.sku_id: item for item in items}
    selected_by_day: dict[int, list[CountValue]] = defaultdict(list)
    for sku_id, day_number in selected:
        selected_by_day[day_number].append(item_by_sku[sku_id])

    daily: list[DaySummary] = []
    selected_required = 0
    for day_number in range(assumptions.horizon_days):
        day_items = selected_by_day[day_number]
        aisles = {item.aisle_id for item in day_items}
        item_minutes = sum(item.count_minutes for item in day_items)
        setup_minutes = len(aisles) * assumptions.aisle_setup_minutes
        gross_benefit = sum(item.expected_gross_benefit for item in day_items)
        item_labour_cost = sum(item.item_labour_cost for item in day_items)
        setup_labour_cost = len(aisles) * round(
            assumptions.aisle_setup_minutes
            * assumptions.labour_cost_per_minute,
            2,
        )
        selected_required += sum(
            _due_deadline(item, assumptions) is not None for item in day_items
        )
        daily.append(
            DaySummary(
                day_number=day_number + 1,
                sku_ids=tuple(sorted(item.sku_id for item in day_items)),
                item_minutes=item_minutes,
                setup_minutes=setup_minutes,
                total_minutes=item_minutes + setup_minutes,
                gross_benefit=gross_benefit,
                item_labour_cost=item_labour_cost,
                setup_labour_cost=setup_labour_cost,
                net_value=gross_benefit - item_labour_cost - setup_labour_cost,
            )
        )

    objective = sum(day.net_value for day in daily)
    return PlanResult(
        method=method,
        status=status,
        selected=tuple(sorted(selected, key=lambda selection: (selection[1], selection[0]))),
        objective_value=objective,
        best_bound=best_bound,
        relative_gap=relative_gap,
        solve_seconds=elapsed,
        required_items=sum(_due_deadline(item, assumptions) is not None for item in items),
        required_items_selected=selected_required,
        daily=tuple(daily),
        message=message,
    )


def _day_usage(
    selected: Sequence[tuple[str, int]],
    item_by_sku: dict[str, CountValue],
    day_number: int,
    assumptions: ValueAssumptions,
) -> tuple[float, set[str]]:
    day_items = [
        item_by_sku[sku_id] for sku_id, selected_day in selected
        if selected_day == day_number
    ]
    aisles = {item.aisle_id for item in day_items}
    used_minutes = sum(item.count_minutes for item in day_items)
    used_minutes += len(aisles) * assumptions.aisle_setup_minutes
    return used_minutes, aisles


def _can_add(
    item: CountValue,
    day_number: int,
    selected: Sequence[tuple[str, int]],
    item_by_sku: dict[str, CountValue],
    assumptions: ValueAssumptions,
) -> bool:
    used_minutes, aisles = _day_usage(selected, item_by_sku, day_number, assumptions)
    added_setup = (
        0.0 if item.aisle_id in aisles else assumptions.aisle_setup_minutes
    )
    return (
        used_minutes + item.count_minutes + added_setup
        <= assumptions.daily_capacity_minutes + 1e-9
    )


def _fits_current_usage(
    item: CountValue,
    day_number: int,
    item_minutes: Sequence[float],
    aisles_by_day: Sequence[set[str]],
    assumptions: ValueAssumptions,
) -> bool:
    added_setup = (
        0.0
        if item.aisle_id in aisles_by_day[day_number]
        else assumptions.aisle_setup_minutes
    )
    used_minutes = (
        item_minutes[day_number]
        + len(aisles_by_day[day_number]) * assumptions.aisle_setup_minutes
    )
    return (
        used_minutes + item.count_minutes + added_setup
        <= assumptions.daily_capacity_minutes + 1e-9
    )


def _add_required_counts(
    items: Sequence[CountValue], assumptions: ValueAssumptions
) -> tuple[list[tuple[str, int]], str | None]:
    item_by_sku = {item.sku_id: item for item in items}
    selected: list[tuple[str, int]] = []
    required = [
        item for item in items if _due_deadline(item, assumptions) is not None
    ]
    required.sort(
        key=lambda item: (
            _due_deadline(item, assumptions),
            item.aisle_id,
            -item.count_minutes,
            item.sku_id,
        )
    )

    for item in required:
        deadline = _due_deadline(item, assumptions)
        assert deadline is not None
        feasible_days = [
            day_number
            for day_number in range(deadline + 1)
            if _can_add(item, day_number, selected, item_by_sku, assumptions)
        ]
        if not feasible_days:
            return [], (
                f"compliance counts cannot fit by day {deadline + 1}; "
                f"SKU {item.sku_id} is required"
            )
        chosen_day = min(
            feasible_days,
            key=lambda day_number: (
                0
                if item.aisle_id
                in _day_usage(selected, item_by_sku, day_number, assumptions)[1]
                else assumptions.aisle_setup_minutes,
                _day_usage(selected, item_by_sku, day_number, assumptions)[0],
                day_number,
            ),
        )
        selected.append((item.sku_id, chosen_day))
    return selected, None


def _ranked_score(item: CountValue, priority: str, rng: random.Random) -> float:
    if priority == "random":
        return rng.random()
    if priority == "abc":
        return float({"A": 3, "B": 2, "C": 1}[item.abc_class])
    if priority == "probability":
        return item.gap_probability
    if priority == "net_value":
        return item.net_item_value
    raise ValueError(f"unknown ranked-plan priority {priority!r}")


def build_ranked_plan(
    items: Sequence[CountValue],
    assumptions: ValueAssumptions,
    *,
    priority: str,
    seed: int = 42,
) -> PlanResult:
    """Build a capacity-feasible ranking baseline after reserving compliance."""
    _validate_items(items, assumptions)
    started = time.monotonic()
    selected, reason = _add_required_counts(items, assumptions)
    method = {
        "random": "Random",
        "abc": "ABC rotation",
        "probability": "Top probability",
        "net_value": "Top expected net value",
    }.get(priority, priority)
    if reason:
        return _empty_result(
            method,
            "INFEASIBLE",
            items,
            assumptions,
            time.monotonic() - started,
            reason,
        )

    rng = random.Random(seed)
    scores = {
        item.sku_id: _ranked_score(item, priority, rng)
        for item in items
    }
    item_by_sku = {item.sku_id: item for item in items}
    selected_skus = {sku_id for sku_id, _ in selected}
    ranked_items = sorted(
        (item for item in items if item.sku_id not in selected_skus),
        key=lambda item: (-scores[item.sku_id], item.sku_id),
    )
    item_minutes = [0.0] * assumptions.horizon_days
    aisles_by_day = [set() for _ in range(assumptions.horizon_days)]
    for sku_id, day_number in selected:
        item = item_by_sku[sku_id]
        item_minutes[day_number] += item.count_minutes
        aisles_by_day[day_number].add(item.aisle_id)

    for item in ranked_items:
        best_days = [
            day_number
            for day_number in range(assumptions.horizon_days)
            if _fits_current_usage(
                item, day_number, item_minutes, aisles_by_day, assumptions
            )
        ]
        if not best_days:
            continue
        chosen_day = min(
            best_days,
            key=lambda day_number: (
                0
                if item.aisle_id in aisles_by_day[day_number]
                else assumptions.aisle_setup_minutes,
                item_minutes[day_number]
                + len(aisles_by_day[day_number])
                * assumptions.aisle_setup_minutes,
                day_number,
            ),
        )
        aisles = aisles_by_day[chosen_day]
        added_setup_cost = (
            0.0
            if item.aisle_id in aisles
            else assumptions.aisle_setup_minutes
            * assumptions.labour_cost_per_minute
        )
        if item.net_item_value - added_setup_cost <= 0:
            continue
        selected.append((item.sku_id, chosen_day))
        selected_skus.add(item.sku_id)
        item_minutes[chosen_day] += item.count_minutes
        aisles.add(item.aisle_id)

    return _make_result(
        method,
        "FEASIBLE",
        selected,
        items,
        assumptions,
        time.monotonic() - started,
    )


def build_compliance_plan(
    items: Sequence[CountValue], assumptions: ValueAssumptions
) -> PlanResult:
    """Build the feasible reference plan containing only counts due for compliance."""
    _validate_items(items, assumptions)
    started = time.monotonic()
    selected, reason = _add_required_counts(items, assumptions)
    if reason:
        return _empty_result(
            "Compliance only",
            "INFEASIBLE",
            items,
            assumptions,
            time.monotonic() - started,
            reason,
        )
    return _make_result(
        "Compliance only",
        "FEASIBLE",
        selected,
        items,
        assumptions,
        time.monotonic() - started,
    )


def build_greedy_plan(
    items: Sequence[CountValue], assumptions: ValueAssumptions
) -> PlanResult:
    """Greedily add the best positive marginal net value per added minute."""
    _validate_items(items, assumptions)
    started = time.monotonic()
    selected, reason = _add_required_counts(items, assumptions)
    if reason:
        return _empty_result(
            "Greedy marginal value",
            "INFEASIBLE",
            items,
            assumptions,
            time.monotonic() - started,
            reason,
        )

    item_by_sku = {item.sku_id: item for item in items}
    selected_skus = {sku_id for sku_id, _ in selected}
    item_minutes = [0.0] * assumptions.horizon_days
    aisles_by_day = [set() for _ in range(assumptions.horizon_days)]
    for sku_id, day_number in selected:
        item = item_by_sku[sku_id]
        item_minutes[day_number] += item.count_minutes
        aisles_by_day[day_number].add(item.aisle_id)
    while True:
        best_choice: tuple[float, str, int] | None = None
        for item in items:
            if item.sku_id in selected_skus:
                continue
            for day_number in range(assumptions.horizon_days):
                if not _fits_current_usage(
                    item, day_number, item_minutes, aisles_by_day, assumptions
                ):
                    continue
                aisles = aisles_by_day[day_number]
                setup_minutes = (
                    0.0
                    if item.aisle_id in aisles
                    else assumptions.aisle_setup_minutes
                )
                marginal_net_value = (
                    item.net_item_value
                    - setup_minutes * assumptions.labour_cost_per_minute
                )
                added_minutes = item.count_minutes + setup_minutes
                if marginal_net_value <= 0:
                    continue
                ratio = marginal_net_value / added_minutes
                choice = (ratio, item.sku_id, day_number)
                if best_choice is None or (
                    ratio > best_choice[0]
                    or (
                        ratio == best_choice[0]
                        and (item.sku_id, day_number)
                        < (best_choice[1], best_choice[2])
                    )
                ):
                    best_choice = choice
        if best_choice is None:
            break
        _, sku_id, day_number = best_choice
        selected.append((sku_id, day_number))
        selected_skus.add(sku_id)
        item = item_by_sku[sku_id]
        item_minutes[day_number] += item.count_minutes
        aisles_by_day[day_number].add(item.aisle_id)

    return _make_result(
        "Greedy marginal value",
        "FEASIBLE",
        selected,
        items,
        assumptions,
        time.monotonic() - started,
    )


def solve_cp_sat(
    items: Sequence[CountValue],
    assumptions: ValueAssumptions,
    *,
    time_limit_seconds: float = 30.0,
    seed: int = 42,
) -> PlanResult:
    """Solve the aisle-setup count plan with OR-Tools CP-SAT."""
    _validate_items(items, assumptions)
    if time_limit_seconds <= 0:
        raise ValueError("time_limit_seconds must be positive")
    try:
        from ortools.sat.python import cp_model
    except ImportError as error:
        raise RuntimeError(
            "CP-SAT is optional; install requirements-optimization.txt"
        ) from error

    started = time.monotonic()
    horizon = assumptions.horizon_days
    aisles = sorted({item.aisle_id for item in items})
    item_by_sku = {item.sku_id: item for item in items}
    model = cp_model.CpModel()
    count = {
        (item.sku_id, day): model.NewBoolVar(f"count_{item.sku_id}_{day}")
        for item in items
        for day in range(horizon)
    }
    visit = {
        (aisle, day): model.NewBoolVar(f"visit_{aisle}_{day}")
        for aisle in aisles
        for day in range(horizon)
    }

    for item in items:
        item_vars = [count[item.sku_id, day] for day in range(horizon)]
        model.Add(sum(item_vars) <= 1)
        deadline = _due_deadline(item, assumptions)
        if deadline is not None:
            model.Add(sum(item_vars[: deadline + 1]) == 1)
            for day in range(deadline + 1, horizon):
                model.Add(item_vars[day] == 0)
        for day in range(horizon):
            model.Add(count[item.sku_id, day] <= visit[item.aisle_id, day])

    capacity_ticks = round(assumptions.daily_capacity_minutes * 100)
    setup_ticks = round(assumptions.aisle_setup_minutes * 100)
    for day in range(horizon):
        model.Add(
            sum(round(item.count_minutes * 100) * count[item.sku_id, day] for item in items)
            + setup_ticks * sum(visit[aisle, day] for aisle in aisles)
            <= capacity_ticks
        )

    setup_cost_cents = round(
        assumptions.aisle_setup_minutes
        * assumptions.labour_cost_per_minute
        * 100
    )
    model.Maximize(
        sum(
            round(item.net_item_value * 100) * count[item.sku_id, day]
            for item in items
            for day in range(horizon)
        )
        - setup_cost_cents
        * sum(visit[aisle, day] for aisle in aisles for day in range(horizon))
    )

    greedy = build_greedy_plan(items, assumptions)
    if greedy.feasible:
        selected = set(greedy.selected)
        opened_aisles = {
            (item_by_sku[sku_id].aisle_id, day) for sku_id, day in selected
        }
        for key, variable in count.items():
            model.AddHint(variable, int(key in selected))
        for key, variable in visit.items():
            model.AddHint(variable, int(key in opened_aisles))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = seed
    status_code = solver.Solve(model)
    elapsed = time.monotonic() - started
    if status_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        status_name = solver.StatusName(status_code).upper()
        return _empty_result(
            "CP-SAT",
            status_name,
            items,
            assumptions,
            elapsed,
            f"solver returned {solver.StatusName(status_code)}",
        )

    selected = [
        (item.sku_id, day)
        for item in items
        for day in range(horizon)
        if solver.Value(count[item.sku_id, day])
    ]
    objective = solver.ObjectiveValue() / 100.0
    bound = solver.BestObjectiveBound() / 100.0
    relative_gap = max(0.0, bound - objective) / max(abs(objective), 1e-9)
    return _make_result(
        "CP-SAT",
        solver.StatusName(status_code).upper(),
        selected,
        items,
        assumptions,
        elapsed,
        best_bound=bound,
        relative_gap=relative_gap,
    )


def solve_milp(
    items: Sequence[CountValue],
    assumptions: ValueAssumptions,
    *,
    time_limit_seconds: float = 30.0,
) -> PlanResult:
    """Solve the same binary model using SciPy's HiGHS MILP interface."""
    _validate_items(items, assumptions)
    if time_limit_seconds <= 0:
        raise ValueError("time_limit_seconds must be positive")
    try:
        import numpy as np
        from scipy.optimize import Bounds, LinearConstraint, milp
        from scipy.sparse import coo_array
    except ImportError as error:
        raise RuntimeError(
            "The HiGHS MILP comparison is optional; install requirements-optimization.txt"
        ) from error

    started = time.monotonic()
    horizon = assumptions.horizon_days
    aisles = sorted({item.aisle_id for item in items})
    item_count = len(items)
    aisle_count = len(aisles)
    variable_count = item_count * horizon + aisle_count * horizon
    x_index = {
        (item_index, day): item_index * horizon + day
        for item_index in range(item_count)
        for day in range(horizon)
    }
    y_index = {
        (aisle_index, day): item_count * horizon + aisle_index * horizon + day
        for aisle_index in range(aisle_count)
        for day in range(horizon)
    }
    aisle_index_by_name = {aisle: index for index, aisle in enumerate(aisles)}
    lower_bounds = np.zeros(variable_count)
    upper_bounds = np.ones(variable_count)
    objective = np.zeros(variable_count)
    rows: list[int] = []
    columns: list[int] = []
    coefficients: list[float] = []
    constraint_lower: list[float] = []
    constraint_upper: list[float] = []

    def add_constraint(
        terms: Sequence[tuple[int, float]], lower: float, upper: float
    ) -> None:
        row_number = len(constraint_lower)
        for variable_index, coefficient in terms:
            rows.append(row_number)
            columns.append(variable_index)
            coefficients.append(coefficient)
        constraint_lower.append(lower)
        constraint_upper.append(upper)

    for item_index, item in enumerate(items):
        item_terms = [
            (x_index[item_index, day], 1.0) for day in range(horizon)
        ]
        add_constraint(item_terms, 0.0, 1.0)
        deadline = _due_deadline(item, assumptions)
        if deadline is not None:
            add_constraint(item_terms[: deadline + 1], 1.0, 1.0)
            for day in range(deadline + 1, horizon):
                upper_bounds[x_index[item_index, day]] = 0.0
        for day in range(horizon):
            add_constraint(
                (
                    (x_index[item_index, day], 1.0),
                    (
                        y_index[aisle_index_by_name[item.aisle_id], day],
                        -1.0,
                    ),
                ),
                -np.inf,
                0.0,
            )
            objective[x_index[item_index, day]] = -round(
                item.net_item_value * 100
            )

    for day in range(horizon):
        terms = [
            (
                x_index[item_index, day],
                round(item.count_minutes * 100),
            )
            for item_index, item in enumerate(items)
        ]
        terms.extend(
            (
                y_index[aisle_index, day],
                round(assumptions.aisle_setup_minutes * 100),
            )
            for aisle_index in range(aisle_count)
        )
        add_constraint(terms, -np.inf, round(assumptions.daily_capacity_minutes * 100))

    setup_cost_cents = round(
        assumptions.aisle_setup_minutes
        * assumptions.labour_cost_per_minute
        * 100
    )
    for aisle_index in range(aisle_count):
        for day in range(horizon):
            objective[y_index[aisle_index, day]] = setup_cost_cents

    matrix = coo_array(
        (coefficients, (rows, columns)),
        shape=(len(constraint_lower), variable_count),
    ).tocsc()
    result = milp(
        c=objective,
        integrality=np.ones(variable_count, dtype=int),
        bounds=Bounds(lower_bounds, upper_bounds),
        constraints=LinearConstraint(
            matrix, np.asarray(constraint_lower), np.asarray(constraint_upper)
        ),
        options={"disp": False, "time_limit": time_limit_seconds, "mip_rel_gap": 0.01},
    )
    elapsed = time.monotonic() - started

    if result.x is None:
        status_names = {
            1: "TIME_LIMIT",
            2: "INFEASIBLE",
            3: "UNBOUNDED",
            4: "ERROR",
        }
        return _empty_result(
            "MILP / HiGHS",
            status_names.get(result.status, "UNKNOWN"),
            items,
            assumptions,
            elapsed,
            str(result.message),
        )

    selected = [
        (item.sku_id, day)
        for item_index, item in enumerate(items)
        for day in range(horizon)
        if result.x[x_index[item_index, day]] > 0.5
    ]
    objective_value = -float(result.fun) / 100.0
    bound = (
        -float(result.mip_dual_bound) / 100.0
        if result.mip_dual_bound is not None
        else None
    )
    gap = (
        float(result.mip_gap)
        if getattr(result, "mip_gap", None) is not None
        else None
    )
    status = "OPTIMAL" if result.status == 0 else "FEASIBLE"
    return _make_result(
        "MILP / HiGHS",
        status,
        selected,
        items,
        assumptions,
        elapsed,
        best_bound=bound,
        relative_gap=gap,
        message=str(result.message),
    )


def write_plan_csv(
    path: Path,
    result: PlanResult,
    items: Sequence[CountValue],
    plan_start: date,
    assumptions: ValueAssumptions,
) -> None:
    if not result.feasible:
        raise ValueError(f"cannot export a plan with status {result.status}")
    path.parent.mkdir(parents=True, exist_ok=True)
    item_by_sku = {item.sku_id: item for item in items}
    columns = (
        "date",
        "sku_id",
        "aisle_id",
        "category",
        "abc_class",
        "gap_probability",
        "expected_gross_benefit",
        "item_labour_cost",
        "net_item_value",
        "count_minutes",
        "days_since_last_count",
        "compliance_required",
    )
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for sku_id, day_number in result.selected:
            item = item_by_sku[sku_id]
            writer.writerow(
                {
                    "date": (plan_start + timedelta(days=day_number)).isoformat(),
                    "sku_id": item.sku_id,
                    "aisle_id": item.aisle_id,
                    "category": item.category,
                    "abc_class": item.abc_class,
                    "gap_probability": f"{item.gap_probability:.6f}",
                    "expected_gross_benefit": f"{item.expected_gross_benefit:.2f}",
                    "item_labour_cost": f"{item.item_labour_cost:.2f}",
                    "net_item_value": f"{item.net_item_value:.2f}",
                    "count_minutes": f"{item.count_minutes:.2f}",
                    "days_since_last_count": item.days_since_last_count,
                    "compliance_required": int(
                        _due_deadline(item, assumptions) is not None
                    ),
                }
            )


def write_optimization_report(
    path: Path,
    results: Sequence[PlanResult],
    items: Sequence[CountValue],
    assumptions: ValueAssumptions,
    plan_start: date,
    sensitivity_results: Sequence[tuple[str, float, PlanResult]],
    demand_source: str = "synthetic_poisson",
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        file.write("# Day 4: count value and seven-day plan\n\n")
        file.write(
            "All model probabilities are simulator-only. The value model uses "
            "explicit placeholder assumptions and estimates phantom-gap margin "
            "protected; it is not measured retailer ROI and excludes ghost-shortage "
            "benefits.\n\n"
        )
        file.write(f"Demand input: `{demand_source}`. ")
        if demand_source == "m5_observed_sales_proxy":
            file.write(
                "M5 recorded sales are used as a demand-path proxy, not as verified "
                "uncensored demand; gap labels remain simulator-generated.\n\n"
            )
        else:
            file.write("Demand is generated by the synthetic simulator.\n\n")
        file.write(f"Plan starts: {plan_start.isoformat()}.\n\n")
        file.write(
            "## Value assumptions\n\n"
            f"- Share of material gaps treated as phantom: "
            f"{assumptions.phantom_gap_share:.0%} (assumed).\n"
            f"- Probability a count resolves the issue: "
            f"{assumptions.recovery_probability:.0%} (assumed).\n"
            f"- Remaining impact duration: {assumptions.remaining_impact_days:.1f} "
            "days (assumed).\n"
            f"- Labour: ${assumptions.labour_cost_per_minute:.2f}/minute "
            "(placeholder from PROBLEM.md).\n"
            f"- Capacity: {assumptions.daily_capacity_minutes:.0f} minutes/day; "
            f"{assumptions.aisle_setup_minutes:.1f} minutes per aisle/day; "
            f"{assumptions.horizon_days} days; compliance interval "
            f"{assumptions.compliance_days} days.\n\n"
        )
        file.write(
            "For SKU i, gross benefit is `P(material gap) × phantom share × "
            "recovery probability × impact days × daily demand prior × unit "
            "margin`. The count's item labour is subtracted once in item net "
            "value. Aisle setup labour is charged once per visited aisle/day "
            "in the optimizer objective. Gap magnitude is not multiplied in "
            "because daily demand at risk already converts the assumed impact "
            "duration into units; no ghost-shortage value or additional "
            "false-positive penalty is claimed.\n\n"
        )
        file.write("## Feasible-plan comparison\n\n")
        file.write(
            "The do-nothing reference has $0 count value but is infeasible when "
            "any SKU is due for the 90-day compliance floor. `Compliance only` "
            "is the like-for-like feasible reference plan; the ABC baseline "
            "includes additional positive-value counts when capacity permits.\n\n"
        )
        file.write(
            "| Method | Status | Counts | Compliance due / selected | "
            "Net expected value ($) | Net $/labour hour | Max day minutes | "
            "Solve seconds | Bound ($) | Gap |\n"
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|\n"
        )
        due_count = sum(
            _due_deadline(item, assumptions) is not None for item in items
        )
        no_action_status = "INFEASIBLE" if due_count else "FEASIBLE"
        no_action_due = f"{due_count} / 0"
        file.write(
            f"| Do nothing (reference) | {no_action_status} | 0 | "
            f"{no_action_due} | 0.00 | n/a | 0.00 | n/a | n/a | n/a |\n"
        )
        for result in results:
            if result.feasible:
                net_value = f"{result.objective_value:.2f}"
                net_hour = (
                    "n/a"
                    if result.net_per_labor_hour is None
                    else f"{result.net_per_labor_hour:.2f}"
                )
                max_minutes = f"{max(day.total_minutes for day in result.daily):.2f}"
                due = f"{result.required_items} / {result.required_items_selected}"
            else:
                net_value = net_hour = max_minutes = due = "n/a"
            bound = (
                "n/a" if result.best_bound is None else f"{result.best_bound:.2f}"
            )
            gap = (
                "n/a"
                if result.relative_gap is None
                else f"{result.relative_gap:.4f}"
            )
            file.write(
                f"| {result.method} | {result.status} | {result.selected_count} "
                f"| {due} | {net_value} | {net_hour} | {max_minutes} "
                f"| {result.solve_seconds:.3f} | {bound} | {gap} |\n"
            )

        file.write("\n## Sensitivity to value assumptions\n\n")
        file.write(
            "Each row reruns the HiGHS MILP with one assumption changed and "
            "the other two held at their configured values. `Discretionary` "
            "counts exclude compliance-required items; all scenario values "
            "remain assumption-driven.\n\n"
        )
        file.write(
            "| Changed assumption | Value | Status | Counts | Discretionary "
            "| Net expected value ($) | Best bound ($) | Gap | Solve seconds |\n"
            "|---|---:|---|---:|---:|---:|---:|---:|---:|\n"
        )
        for assumption_name, assumption_value, result in sensitivity_results:
            if result.feasible:
                discretionary = (
                    result.selected_count - result.required_items_selected
                )
                net_value = (
                    "n/a"
                    if result.objective_value is None
                    else f"{result.objective_value:.2f}"
                )
            else:
                discretionary = 0
                net_value = "n/a"
            bound = (
                "n/a" if result.best_bound is None else f"{result.best_bound:.2f}"
            )
            gap = (
                "n/a"
                if result.relative_gap is None
                else f"{result.relative_gap:.4f}"
            )
            file.write(
                f"| {assumption_name} | {assumption_value:.2f} "
                f"| {result.status} | {result.selected_count} | {discretionary} "
                f"| {net_value} | {bound} | {gap} "
                f"| {result.solve_seconds:.3f} |\n"
            )

        feasible_results = [result for result in results if result.feasible]
        if not feasible_results:
            file.write("No feasible plan was returned by any method.\n")
            return
        best_result = max(
            feasible_results,
            key=lambda result: (
                (
                    float("-inf")
                    if result.objective_value is None
                    else result.objective_value
                ),
                result.status == "OPTIMAL",
                result.method == "MILP / HiGHS",
            ),
        )
        item_by_sku = {item.sku_id: item for item in items}
        file.write(f"\n## Selected plan: {best_result.method}\n\n")
        file.write(
            "The detailed item assignments are in the companion CSV. Daily "
            "totals include item minutes and one setup charge per visited aisle.\n\n"
        )
        file.write(
            "| Day | Date | Counts | Aisles | Item minutes | Setup minutes | "
            "Total minutes | Expected gross benefit ($) | Net value ($) |\n"
            "|---:|---|---:|---:|---:|---:|---:|---:|---:|\n"
        )
        for day in best_result.daily:
            file.write(
                f"| {day.day_number} | "
                f"{(plan_start + timedelta(days=day.day_number - 1)).isoformat()} "
                f"| {len(day.sku_ids)} | "
                f"{len({item_by_sku[sku_id].aisle_id for sku_id in day.sku_ids})} "
                f"| {day.item_minutes:.2f} | {day.setup_minutes:.2f} "
                f"| {day.total_minutes:.2f} | {day.gross_benefit:.2f} "
                f"| {day.net_value:.2f} |\n"
            )
