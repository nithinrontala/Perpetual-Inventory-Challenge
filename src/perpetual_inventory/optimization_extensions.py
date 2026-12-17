"""Modules 05-06 extensions: category value, associate skills, Pareto frontier, and routing."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Sequence

from perpetual_inventory.count_optimizer import (
    PlanResult,
    _due_deadline,
    build_greedy_plan,
)
from perpetual_inventory.gap_model import RiskCandidate, analyze_gap_model
from perpetual_inventory.simulator import SimulationConfig
from perpetual_inventory.value_model import (
    CountValue,
    ValueAssumptions,
    estimate_all_count_values,
)


CATEGORY_VALUE_PRIORS: dict[str, tuple[float, float, float]] = {
    # category: (recovery_probability, remaining_impact_days, ghost_shortage_unit_cost_factor)
    "Fresh Produce": (0.65, 2.5, 0.18),
    "Dairy & Eggs": (0.75, 2.5, 0.18),
    "Meat & Seafood": (0.70, 3.0, 0.18),
    "Bakery": (0.65, 2.5, 0.18),
    "Frozen": (0.80, 5.0, 0.03),
    "Packaged Grocery": (0.75, 6.0, 0.02),
    "Beverages": (0.75, 4.5, 0.02),
    "Snacks & Confectionery": (0.70, 4.5, 0.03),
    "Household & Cleaning": (0.65, 6.5, 0.02),
    "Health & Beauty": (0.60, 5.5, 0.03),
}


@dataclass(frozen=True)
class AssociateProfile:
    associate_id: str
    daily_minutes: tuple[float, ...]  # length 7; sums to 240/day across associates
    skills: frozenset[str]


DEFAULT_ASSOCIATES: tuple[AssociateProfile, ...] = (
    AssociateProfile(
        associate_id="W1_General_Fresh",
        daily_minutes=(90.0, 90.0, 80.0, 80.0, 80.0, 70.0, 70.0),
        skills=frozenset({"general", "fresh_weight"}),
    ),
    AssociateProfile(
        associate_id="W2_Locked_HBA",
        daily_minutes=(80.0, 80.0, 80.0, 80.0, 80.0, 90.0, 90.0),
        skills=frozenset({"general", "locked_case"}),
    ),
    AssociateProfile(
        associate_id="W3_Service_Meat",
        daily_minutes=(70.0, 70.0, 80.0, 80.0, 80.0, 80.0, 80.0),
        skills=frozenset({"general", "service_counter"}),
    ),
)


def required_skill(category: str) -> str:
    if category == "Health & Beauty":
        return "locked_case"
    if category == "Meat & Seafood":
        return "service_counter"
    if category == "Fresh Produce":
        return "fresh_weight"
    return "general"


@dataclass(frozen=True)
class AssociateScheduleSummary:
    assigned_counts: int
    required_selected: int
    net_value: float
    associate_minutes: dict[str, float]
    workload_spread_minutes: float
    aisle_route_steps: dict[int, tuple[str, ...]]
    routed_walk_distance: int
    unrouted_walk_distance: int


@dataclass(frozen=True)
class ParetoPoint:
    daily_minutes_cap: float
    counts: int
    discretionary_counts: int
    aisles_visited: int
    gross_benefit: float
    total_labour_cost: float
    net_value: float
    marginal_dollar_per_hour: float | None


@dataclass(frozen=True)
class AisleBundleExample:
    bundled_aisle: str
    bundled_skus: tuple[str, ...]
    bundled_net_value: float
    isolated_aisle: str
    isolated_sku: str
    isolated_net_value: float


@dataclass(frozen=True)
class OptimizationExtensionReport:
    seed: int
    sku_count: int
    submodularity_counterexample: str
    category_value_net: float
    category_value_counts: int
    uniform_value_net: float
    uniform_value_counts: int
    robust_net: float
    robust_counts: int
    associate_summary: AssociateScheduleSummary
    pareto_frontier: tuple[ParetoPoint, ...]
    aisle_bundle_example: AisleBundleExample | None


def estimate_category_aware_values(
    candidates: list[RiskCandidate], assumptions: ValueAssumptions
) -> list[CountValue]:
    """Category-specific recovery, persistence, and ghost-shortage holding/spoilage value."""
    out: list[CountValue] = []
    for c in candidates:
        rec, imp_days, ghost_factor = CATEGORY_VALUE_PRIORS.get(
            c.category, (assumptions.recovery_probability, assumptions.remaining_impact_days, 0.03)
        )
        phantom_gross = (
            c.gap_probability
            * assumptions.phantom_gap_share
            * rec
            * imp_days
            * c.demand_prior
            * c.unit_margin
        )
        # Ghost-shortage over-ordering / spoilage mitigation (without double counting phantom lost margin)
        unit_cost = c.unit_margin / 0.30 * 0.70 if c.unit_margin > 0 else 0.0
        ghost_gross = (
            c.gap_probability
            * (1.0 - assumptions.phantom_gap_share)
            * rec
            * ghost_factor
            * max(1.0, c.demand_prior * 2.0)
            * unit_cost
        )
        gross = round(phantom_gross + ghost_gross, 2)
        labour = round(c.count_minutes * assumptions.labour_cost_per_minute, 2)
        out.append(
            CountValue(
                sku_id=c.sku_id,
                category=c.category,
                aisle_id=c.aisle_id,
                abc_class=c.abc_class,
                count_minutes=c.count_minutes,
                demand_prior=c.demand_prior,
                unit_margin=c.unit_margin,
                gap_probability=c.gap_probability,
                days_since_last_count=c.days_since_last_count,
                expected_gross_benefit=gross,
                item_labour_cost=labour,
                net_item_value=round(gross - labour, 2),
            )
        )
    return out


def _aisle_number(aisle_id: str) -> int:
    digits = "".join(ch for ch in aisle_id if ch.isdigit())
    return int(digits) if digits else 0


def _aisle_route_distance(aisles: list[str]) -> int:
    if len(aisles) <= 1:
        return 0
    nums = [_aisle_number(a) for a in aisles]
    return sum(abs(b - a) for a, b in zip(nums, nums[1:]))


def schedule_with_associates_and_routing(
    items: list[CountValue],
    assumptions: ValueAssumptions,
    associates: tuple[AssociateProfile, ...] = DEFAULT_ASSOCIATES,
) -> AssociateScheduleSummary:
    """Assign a feasible 7-day plan directly to 3 skill-constrained associates + route aisles."""
    item_by_sku = {i.sku_id: i for i in items}
    assoc_by_id = {a.associate_id: a for a in associates}
    used_min: dict[tuple[str, int], float] = defaultdict(float)
    opened_aisles: dict[int, set[str]] = defaultdict(set)
    day_aisle_order_unrouted: dict[int, list[str]] = defaultdict(list)
    assigned: list[tuple[str, int, str]] = []  # (sku_id, day, associate_id)
    selected_skus: set[str] = set()

    def _can_assign(item: CountValue, day: int, assoc: AssociateProfile) -> tuple[bool, float]:
        if required_skill(item.category) not in assoc.skills:
            return False, 0.0
        setup_add = 0.0 if item.aisle_id in opened_aisles[day] else assumptions.aisle_setup_minutes
        # Charge setup to the associate opening the aisle; enforce both individual & aggregate daily cap
        if used_min[(assoc.associate_id, day)] + item.count_minutes + setup_add > assoc.daily_minutes[day] + 1e-9:
            return False, 0.0
        day_total = sum(used_min[(a.associate_id, day)] for a in associates)
        if day_total + item.count_minutes + setup_add > assumptions.daily_capacity_minutes + 1e-9:
            return False, 0.0
        return True, setup_add

    # Step 1: hard compliance items sorted by tightest deadline
    required = [i for i in items if _due_deadline(i, assumptions) is not None]
    required.sort(key=lambda i: (_due_deadline(i, assumptions), i.aisle_id, -i.count_minutes, i.sku_id))
    req_selected = 0
    for item in required:
        deadline = _due_deadline(item, assumptions)
        assert deadline is not None
        best_opt: tuple[float, float, int, str, float] | None = None
        for d in range(deadline + 1):
            for assoc in associates:
                ok, setup_add = _can_assign(item, d, assoc)
                if not ok:
                    continue
                # Prefer already-open aisle, then least-loaded associate for workload balance
                key = (
                    setup_add,
                    used_min[(assoc.associate_id, d)],
                    d,
                    assoc.associate_id,
                    setup_add,
                )
                if best_opt is None or key[:4] < best_opt[:4]:
                    best_opt = key
        if best_opt is not None:
            _, _, chosen_d, chosen_w, setup_add = best_opt
            used_min[(chosen_w, chosen_d)] += item.count_minutes + setup_add
            if item.aisle_id not in opened_aisles[chosen_d]:
                opened_aisles[chosen_d].add(item.aisle_id)
                day_aisle_order_unrouted[chosen_d].append(item.aisle_id)
            assigned.append((item.sku_id, chosen_d, chosen_w))
            selected_skus.add(item.sku_id)
            req_selected += 1

    # Step 2: greedy marginal net value per added minute across (item, day, associate) with workload tie-break
    positive_candidates = [item for item in items if item.net_item_value > 0]
    while True:
        best_choice: tuple[float, float, str, int, str, float] | None = None
        for item in positive_candidates:
            if item.sku_id in selected_skus:
                continue
            for d in range(assumptions.horizon_days):
                for assoc in associates:
                    ok, setup_add = _can_assign(item, d, assoc)
                    if not ok:
                        continue
                    marg_net = item.net_item_value - setup_add * assumptions.labour_cost_per_minute
                    if marg_net <= 0:
                        continue
                    ratio = marg_net / (item.count_minutes + setup_add)
                    # Mild workload-balancing tie-breaker (-used_min)
                    cand = (ratio, -used_min[(assoc.associate_id, d)], item.sku_id, d, assoc.associate_id, setup_add)
                    if best_choice is None or (cand[0], cand[1]) > (best_choice[0], best_choice[1]):
                        best_choice = cand
        if best_choice is None:
            break
        _, _, sku_id, chosen_d, chosen_w, setup_add = best_choice
        item = item_by_sku[sku_id]
        used_min[(chosen_w, chosen_d)] += item.count_minutes + setup_add
        if item.aisle_id not in opened_aisles[chosen_d]:
            opened_aisles[chosen_d].add(item.aisle_id)
            day_aisle_order_unrouted[chosen_d].append(item.aisle_id)
        assigned.append((sku_id, chosen_d, chosen_w))
        selected_skus.add(sku_id)

    assoc_totals = {
        a.associate_id: sum(used_min[(a.associate_id, d)] for d in range(assumptions.horizon_days))
        for a in associates
    }
    spread = max(assoc_totals.values()) - min(assoc_totals.values()) if assoc_totals else 0.0
    net_val = sum(item_by_sku[sku].net_item_value for sku, _, _ in assigned) - sum(
        len(aisles) * round(assumptions.aisle_setup_minutes * assumptions.labour_cost_per_minute, 2)
        for aisles in opened_aisles.values()
    )

    routed: dict[int, tuple[str, ...]] = {}
    routed_dist = 0
    unrouted_dist = 0
    for d in range(assumptions.horizon_days):
        seq = sorted(opened_aisles[d], key=_aisle_number)
        routed[d + 1] = tuple(seq)
        routed_dist += _aisle_route_distance(seq)
        # Unrouted baseline: visit that day's aisles in decreasing SKU risk order (naive priority list)
        day_skus = [sku for sku, day_i, _ in assigned if day_i == d]
        day_skus.sort(key=lambda s: -item_by_sku[s].gap_probability)
        risk_aisle_seq: list[str] = []
        for s in day_skus:
            a = item_by_sku[s].aisle_id
            if a not in risk_aisle_seq:
                risk_aisle_seq.append(a)
        unrouted_dist += _aisle_route_distance(risk_aisle_seq)

    return AssociateScheduleSummary(
        assigned_counts=len(assigned),
        required_selected=req_selected,
        net_value=round(net_val, 2),
        associate_minutes={k: round(v, 2) for k, v in assoc_totals.items()},
        workload_spread_minutes=round(spread, 2),
        aisle_route_steps=routed,
        routed_walk_distance=routed_dist,
        unrouted_walk_distance=unrouted_dist,
    )


def run_optimization_extensions(
    config: SimulationConfig,
    *,
    test_days: int = 28,
    top_k: int = 250,
) -> OptimizationExtensionReport:
    """Run Modules 05-06 extensions on the seeded simulator."""
    model_result = analyze_gap_model(config, test_days=test_days, top_k=top_k)
    base_assumptions = ValueAssumptions()

    uniform_values = estimate_all_count_values(model_result.planning_candidates, base_assumptions)
    uniform_plan = build_greedy_plan(uniform_values, base_assumptions)

    cat_values = estimate_category_aware_values(list(model_result.planning_candidates), base_assumptions)
    cat_plan = build_greedy_plan(cat_values, base_assumptions)

    # Chance-constrained / robust treatment: lower confidence bound on p (effective n=25)
    robust_cands = [
        RiskCandidate(
            sku_id=c.sku_id,
            category=c.category,
            aisle_id=c.aisle_id,
            abc_class=c.abc_class,
            count_minutes=c.count_minutes,
            demand_prior=c.demand_prior,
            unit_margin=c.unit_margin,
            gap_probability=max(0.0, c.gap_probability - 0.5 * math.sqrt(c.gap_probability * (1.0 - c.gap_probability) / 25.0)),
            days_since_last_count=c.days_since_last_count,
        )
        for c in model_result.planning_candidates
    ]
    robust_values = estimate_category_aware_values(robust_cands, base_assumptions)
    robust_plan = build_greedy_plan(robust_values, base_assumptions)

    # Associate & routing schedule
    assoc_summary = schedule_with_associates_and_routing(cat_values, base_assumptions)

    # Pareto frontier over daily capacity budget [120, 180, 240, 300, 360] using category-aware values
    pareto: list[ParetoPoint] = []
    prev_val: float | None = None
    prev_hrs: float | None = None
    for cap in (120.0, 180.0, 240.0, 300.0, 360.0):
        cap_assump = replace(base_assumptions, daily_capacity_minutes=cap)
        p = build_greedy_plan(cat_values, cap_assump)
        if not p.feasible:
            continue
        tot_min = sum(d.total_minutes for d in p.daily)
        tot_hrs = tot_min / 60.0
        gross = sum(d.gross_benefit for d in p.daily)
        lab = sum(d.item_labour_cost + d.setup_labour_cost for d in p.daily)
        aisles = sum(
            len({i.aisle_id for i in cat_values if i.sku_id in d.sku_ids})
            for d in p.daily
        )
        net = p.objective_value or 0.0
        marg_per_hr = None
        if prev_val is not None and prev_hrs is not None and tot_hrs > prev_hrs:
            marg_per_hr = (net - prev_val) / (tot_hrs - prev_hrs)
        pareto.append(
            ParetoPoint(
                daily_minutes_cap=cap,
                counts=p.selected_count,
                discretionary_counts=p.selected_count - p.required_items_selected,
                aisles_visited=aisles,
                gross_benefit=round(gross, 2),
                total_labour_cost=round(lab, 2),
                net_value=round(net, 2),
                marginal_dollar_per_hour=None if marg_per_hr is None else round(marg_per_hr, 2),
            )
        )
        prev_val = net
        prev_hrs = tot_hrs

    # Concrete aisle-clustering demonstration from cat_plan
    item_map = {v.sku_id: v for v in cat_values}
    selected_set = {sku for sku, _ in cat_plan.selected}
    day1_aisles = {item_map[sku].aisle_id for sku, d in cat_plan.selected if d == 0}
    by_aisle_sel: dict[str, list[CountValue]] = defaultdict(list)
    for sku, d in cat_plan.selected:
        if d == 0:
            by_aisle_sel[item_map[sku].aisle_id].append(item_map[sku])

    # Find an unselected positive-net SKU in an unopened aisle vs >=2 smaller SKUs in a bundled day-1 aisle
    unopened_cands = sorted(
        (v for v in cat_values if v.sku_id not in selected_set and v.aisle_id not in day1_aisles and 0 < v.net_item_value < 1.40),
        key=lambda v: -v.net_item_value,
    )
    bundle_aisle = max(
        ((a, skus) for a, skus in by_aisle_sel.items() if len(skus) >= 3),
        key=lambda kv: sum(s.net_item_value for s in kv[1]),
        default=None,
    )
    bundle_example = None
    if unopened_cands and bundle_aisle is not None:
        iso = unopened_cands[0]
        ba, bskus = bundle_aisle
        bnet = sum(s.net_item_value for s in bskus) - round(base_assumptions.aisle_setup_minutes * base_assumptions.labour_cost_per_minute, 2)
        inet = iso.net_item_value - round(base_assumptions.aisle_setup_minutes * base_assumptions.labour_cost_per_minute, 2)
        bundle_example = AisleBundleExample(
            bundled_aisle=ba,
            bundled_skus=tuple(s.sku_id for s in bskus[:4]),
            bundled_net_value=round(bnet, 2),
            isolated_aisle=iso.aisle_id,
            isolated_sku=iso.sku_id,
            isolated_net_value=round(inet, 2),
        )

    counterexample = (
        "Counterexample proving non-submodularity under fixed aisle setup ($1.40): "
        "Let SKU1 and SKU2 share aisle A with net_item_value = $1.00 each. "
        "F({SKU1}) = $1.00 - $1.40 = -$0.40, so marginal gain of adding SKU1 to {} is -$0.40. "
        "Once SKU2 is already in A (F({SKU2}) = -$0.40), adding SKU1 yields F({SKU1, SKU2}) - F({SKU2}) = +$0.60 - (-$0.40) = +$1.00 > -$0.40! "
        "Because marginal value *increases* when a co-aisle item is already selected, set value exhibits supermodular synergy within an aisle rather than strict submodularity."
    )

    return OptimizationExtensionReport(
        seed=config.seed,
        sku_count=config.sku_count,
        submodularity_counterexample=counterexample,
        category_value_net=cat_plan.objective_value or 0.0,
        category_value_counts=cat_plan.selected_count,
        uniform_value_net=uniform_plan.objective_value or 0.0,
        uniform_value_counts=uniform_plan.selected_count,
        robust_net=robust_plan.objective_value or 0.0,
        robust_counts=robust_plan.selected_count,
        associate_summary=assoc_summary,
        pareto_frontier=tuple(pareto),
        aisle_bundle_example=bundle_example,
    )


def write_candidates_csv(path: Path, candidates: Sequence[RiskCandidate]) -> None:
    """Export scored planning candidates for interactive what-if re-optimization."""
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=(
                "sku_id",
                "category",
                "aisle_id",
                "abc_class",
                "count_minutes",
                "demand_prior",
                "unit_margin",
                "gap_probability",
                "days_since_last_count",
            ),
            lineterminator="\n",
        )
        writer.writeheader()
        for c in candidates:
            writer.writerow(
                {
                    "sku_id": c.sku_id,
                    "category": c.category,
                    "aisle_id": c.aisle_id,
                    "abc_class": c.abc_class,
                    "count_minutes": f"{c.count_minutes:.2f}",
                    "demand_prior": f"{c.demand_prior:.4f}",
                    "unit_margin": f"{c.unit_margin:.2f}",
                    "gap_probability": f"{c.gap_probability:.6f}",
                    "days_since_last_count": c.days_since_last_count,
                }
            )


def write_optimization_extensions_report(path: Path, report: OptimizationExtensionReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        f.write("# Modules 05 & 06: Value Model & Optimization Extensions\n\n")
        f.write(
            f"Generated on `STORE_0001` (`seed={report.seed}`, `skus={report.sku_count}`). "
            "All monetary figures use synthetic gap probabilities and documented category value priors.\n\n"
        )
        f.write("## 1. Category-aware value & submodularity proof/counterexample\n\n")
        f.write(f"- **Uniform value model (greedy):** `{report.uniform_value_counts}` counts, net `${report.uniform_value_net:.2f}`\n")
        f.write(f"- **Category-aware + ghost-shortage value (greedy):** `{report.category_value_counts}` counts, net `${report.category_value_net:.2f}`\n")
        f.write(f"- **Chance-constrained / robust value (lower CI on p):** `{report.robust_counts}` counts, net `${report.robust_net:.2f}`\n\n")
        f.write(f"> {report.submodularity_counterexample}\n\n")

        f.write("## 2. Labour-vs-Value Pareto frontier (category-aware greedy)\n\n")
        f.write("| Daily labour cap (min) | Total counts | Discretionary | Aisles visited | Gross benefit ($) | Total labour ($) | Net value ($) | Marginal $/labour hr |\n")
        f.write("|---:|---:|---:|---:|---:|---:|---:|---:|\n")
        for p in report.pareto_frontier:
            marg = "n/a" if p.marginal_dollar_per_hour is None else f"{p.marginal_dollar_per_hour:.2f}"
            f.write(
                f"| {p.daily_minutes_cap:.0f} | {p.counts} | {p.discretionary_counts} | "
                f"{p.aisles_visited} | {p.gross_benefit:.2f} | {p.total_labour_cost:.2f} | "
                f"{p.net_value:.2f} | {marg} |\n"
            )

        a = report.associate_summary
        f.write("\n## 3. Three-associate skill rostering, workload balance & aisle routing\n\n")
        f.write(
            f"- **Selected counts:** `{a.assigned_counts}` (`{a.required_selected}` compliance-required), "
            f"net expected value `${a.net_value:.2f}`.\n"
            f"- **Weekly workload by associate:** "
            + ", ".join(f"`{k}`: {v:.1f} min" for k, v in sorted(a.associate_minutes.items()))
            + f" (max-min spread: `{a.workload_spread_minutes:.1f}` min).\n"
            f"- **In-store aisle routing:** sequenced aisle visits reduce total aisle index travel from "
            f"`{a.unrouted_walk_distance}` steps (naive risk-ranked order) to **`{a.routed_walk_distance}` steps** across the week.\n\n"
        )
        f.write("| Plan day | Ordered aisle sequence |\n|---:|---|\n")
        for d, seq in sorted(a.aisle_route_steps.items()):
            f.write(f"| {d} | {' -> '.join(seq) if seq else '(none)'} |\n")

        if report.aisle_bundle_example is not None:
            ex = report.aisle_bundle_example
            f.write("\n## 4. Aisle-clustering example (why bundles beat isolated items)\n\n")
            f.write(
                f"On Day 1, aisle `{ex.bundled_aisle}` bundles `{', '.join(ex.bundled_skus)}` (etc.), sharing one `$1.40` "
                f"setup charge for **`${ex.bundled_net_value:.2f}` net value**. Meanwhile, isolated candidate "
                f"`{ex.isolated_sku}` in unopened aisle `{ex.isolated_aisle}` would yield **`${ex.isolated_net_value:.2f}`** "
                "after paying a fresh `$1.40` setup fee, so the optimizer correctly skips it.\n"
            )
