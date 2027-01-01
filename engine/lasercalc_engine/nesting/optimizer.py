"""Deterministic multi-start nesting optimization."""
from __future__ import annotations

from math import hypot
from typing import Callable, Sequence

from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.placement_engine import (
    DEFAULT_MAX_CANDIDATES_PER_PART,
    NestingCancelledError,
    NestingResult,
    UnplacedPart,
    nest_parts_multi_sheet,
)

DEFAULT_OPTIMIZATION_STRATEGIES = 5
MAX_OPTIMIZATION_STRATEGIES = 9
DEFAULT_MAX_TOTAL_CANDIDATE_EVALUATIONS = 2_000_000
MAX_TOTAL_CANDIDATE_EVALUATIONS = 20_000_000


def _metrics(part: PartGeometry) -> tuple[float, float, float, float]:
    bounds = part.outer.bounds_mm
    width = max(0.0, bounds[2] - bounds[0])
    height = max(0.0, bounds[3] - bounds[1])
    area = max(0.0, part.outer.area_mm2 - sum(v.area_mm2 for v in part.internal_voids))
    points = part.outer.points
    perimeter = sum(
        hypot(b.x_mm - a.x_mm, b.y_mm - a.y_mm)
        for a, b in zip(points, points[1:])
    )
    return area, perimeter, max(width, height), max(width, height) / max(min(width, height), 1e-9)


def estimate_sheet_lower_bound(
    parts: Sequence[PartGeometry],
    *,
    sheet_width_mm: float,
    sheet_height_mm: float,
    edge_margin_mm: float,
) -> int:
    """Return a conservative area-based lower bound, never a placement promise.

    Part material area is outer area minus its internal void area. The void is
    excluded from material demand but remains forbidden placement space. The
    bound is useful for sizing the search target, not for claiming optimality.
    """
    from lasercalc_engine.nesting.placement_config import build_sheet_usable_bounds

    bounds = build_sheet_usable_bounds(sheet_width_mm, sheet_height_mm, edge_margin_mm)
    usable_area = bounds.width_mm * bounds.height_mm
    material_area = sum(_metrics(part)[0] for part in parts)
    if material_area <= 0.0:
        return 0
    return max(1, int((material_area + usable_area - 1e-9) // usable_area))


def _objective(result: NestingResult) -> tuple[float, ...]:
    """Rank complete layouts by feasibility, sheet count, then compactness.

    Total sheet waste is constant for a fixed sheet size and fixed part set,
    so it cannot distinguish two layouts that use the same number of sheets.
    Use bounding-envelope waste as a deterministic fragmentation proxy:
    envelope area minus actual part material area, summed per sheet.
    """
    fragmentation = 0.0
    height = 0.0
    for sheet in result.sheets:
        if not sheet.placements:
            continue
        min_x = min(placed.bounds_mm[0] for placed in sheet.placements)
        min_y = min(placed.bounds_mm[1] for placed in sheet.placements)
        max_x = max(placed.bounds_mm[2] for placed in sheet.placements)
        max_y = max(placed.bounds_mm[3] for placed in sheet.placements)
        envelope_area = max(0.0, (max_x - min_x) * (max_y - min_y))
        fragmentation += max(0.0, envelope_area - sheet.material_area_mm2)
        height += max(0.0, max_y - sheet.usable_bounds.min_y_mm)
    return (
        float(len(result.unplaced_parts)),
        float(len(result.sheets)),
        fragmentation,
        height,
        float(result.candidate_evaluations),
    )


def _strategies(parts: Sequence[PartGeometry]) -> tuple[tuple[str, tuple[int, ...]], ...]:
    metrics = tuple(_metrics(part) for part in parts)
    indices = tuple(range(len(parts)))
    by_area = tuple(sorted(indices, key=lambda i: (-metrics[i][0], -metrics[i][1], i)))
    by_small = tuple(reversed(by_area))
    alternating: list[int] = []
    left, right = 0, len(by_area) - 1
    while left <= right:
        alternating.append(by_area[left])
        left += 1
        if left <= right:
            alternating.append(by_area[right])
            right -= 1
    candidates = (
        ("source_order", indices),
        ("largest_area", by_area),
        ("largest_bbox", tuple(sorted(indices, key=lambda i: (-(metrics[i][2] ** 2), -metrics[i][3], i)))),
        ("longest_side", tuple(sorted(indices, key=lambda i: (-metrics[i][2], -metrics[i][0], i)))),
        ("alternating_large_small", tuple(alternating)),
        ("compactness", tuple(sorted(indices, key=lambda i: (metrics[i][3], -metrics[i][0], i)))),
        ("smallest_area", by_small),
        ("perimeter_density", tuple(sorted(indices, key=lambda i: (-(metrics[i][1] / max(metrics[i][0], 1e-9)), -metrics[i][0], i)))),
        ("thin_parts_first", tuple(sorted(indices, key=lambda i: (-metrics[i][3], -metrics[i][1], i)))),
    )
    seen: set[tuple[int, ...]] = set()
    unique = []
    for name, order in candidates:
        if order not in seen:
            seen.add(order)
            unique.append((name, order))
    return tuple(unique)


def _sheet_consolidation_order(
    parts: Sequence[PartGeometry],
    result: NestingResult,
) -> tuple[int, ...]:
    """Build a deterministic whole-layout repack order, starting with sparse sheets.

    Every source part is reinserted from scratch. No prior placement is frozen;
    the ordinary placement engine and its independent validator remain the
    authority for every new position.
    """
    source_index = {id(part): index for index, part in enumerate(parts)}
    sheet_groups: list[tuple[float, int, list[int]]] = []
    seen: set[int] = set()
    for sheet in result.sheets:
        indices = [
            source_index[id(placed.source_part)]
            for placed in sheet.placements
            if id(placed.source_part) in source_index
        ]
        seen.update(indices)
        fill = sheet.material_area_mm2 / max(sheet.usable_area_mm2, 1e-9)
        sheet_groups.append((fill, sheet.sheet_index, indices))
    # Reinsert the least-filled sheet first so its parts get first chance to
    # consolidate into the space available on the other sheets.
    ordered: list[int] = []
    for _fill, _sheet_index, indices in sorted(sheet_groups, key=lambda item: (item[0], item[1])):
        ordered.extend(sorted(indices, key=lambda i: (-_metrics(parts[i])[0], i)))
    ordered.extend(i for i in range(len(parts)) if i not in seen)
    # Defensive fallback for duplicate/missing provenance: retain every input
    # exactly once and never silently drop a source part.
    return tuple(dict.fromkeys(ordered)) + tuple(
        i for i in range(len(parts)) if i not in set(ordered)
    )


def nest_parts_optimized(
    parts: tuple[PartGeometry, ...] | list[PartGeometry],
    *,
    max_optimization_strategies: int = DEFAULT_OPTIMIZATION_STRATEGIES,
    max_total_candidate_evaluations: int = DEFAULT_MAX_TOTAL_CANDIDATE_EVALUATIONS,
    cancel_check: Callable[[], bool] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    placement_snapshot_callback: Callable[[int, int, str, tuple[tuple[object, ...], ...], int], None] | None = None,
    **placement_options: object,
) -> NestingResult:
    """Compare deterministic orderings under a base budget for five strategies.

    High-effort modes scale the aggregate budget proportionally so adding
    strategies does not starve each strategy of candidate evaluations.
    """
    if not isinstance(parts, (tuple, list)) or any(not isinstance(part, PartGeometry) for part in parts):
        raise ValueError("parts must contain only validated PartGeometry values")
    if isinstance(max_optimization_strategies, bool) or not isinstance(max_optimization_strategies, int):
        raise ValueError("max_optimization_strategies must be an integer")
    if not 1 <= max_optimization_strategies <= MAX_OPTIMIZATION_STRATEGIES:
        raise ValueError(f"max_optimization_strategies must be in [1, {MAX_OPTIMIZATION_STRATEGIES}]")

    all_strategies = _strategies(parts)[:max_optimization_strategies]
    # Reserve one bounded pass for a seed-informed whole-layout consolidation.
    # With one requested strategy, retain the original single-run behavior.
    base_strategies = all_strategies[:-1] if len(all_strategies) > 1 else all_strategies
    consolidation_slot = len(all_strategies) > 1
    strategies = base_strategies
    strategy_slots = len(base_strategies) + (1 if consolidation_slot else 0)
    if isinstance(max_total_candidate_evaluations, bool) or not isinstance(max_total_candidate_evaluations, int):
        raise ValueError("max_total_candidate_evaluations must be an integer")
    minimum_budget = max(len(parts), 1) * strategy_slots
    if not minimum_budget <= max_total_candidate_evaluations <= MAX_TOTAL_CANDIDATE_EVALUATIONS:
        raise ValueError(
            f"max_total_candidate_evaluations must be between {minimum_budget} and "
            f"{MAX_TOTAL_CANDIDATE_EVALUATIONS}"
        )

    budget_scale = max(1.0, strategy_slots / DEFAULT_OPTIMIZATION_STRATEGIES)
    effective_total_budget = min(
        MAX_TOTAL_CANDIDATE_EVALUATIONS,
        int(max_total_candidate_evaluations * budget_scale),
    )
    per_part_budget = effective_total_budget // strategy_slots // max(len(parts), 1)
    requested_budget = placement_options.get("max_candidates_per_part", DEFAULT_MAX_CANDIDATES_PER_PART)
    if isinstance(requested_budget, bool) or not isinstance(requested_budget, int) or requested_budget < 1:
        raise ValueError("max_candidates_per_part must be a positive integer")
    placement_options["max_candidates_per_part"] = min(requested_budget, per_part_budget)

    best: NestingResult | None = None
    best_score: tuple[float, ...] | None = None
    total_candidate_evaluations = 0
    total = max(len(parts), 1) * strategy_slots
    # Continue comparing bounded strategies even after reaching the area lower
    # bound: later arrangements can still reduce fragmentation at the same
    # sheet count. The aggregate candidate budget bounds the extra work.

    run_orders = list(strategies)
    for strategy_index, (_name, order) in enumerate(run_orders):
        if cancel_check is not None and cancel_check():
            raise NestingCancelledError("Nesting optimization cancelled between strategies")
        ordered_parts = tuple(parts[index] for index in order)

        def report_progress(index: int, count: int) -> None:
            if progress_callback is not None:
                progress_callback(strategy_index * max(count, 1) + index, total)

        def report_snapshot(index: int, count: int, sheets: tuple[tuple[object, ...], ...], evaluations: int) -> None:
            if placement_snapshot_callback is not None:
                placement_snapshot_callback(index, count, _name, sheets, evaluations)

        result = nest_parts_multi_sheet(
            ordered_parts,
            cancel_check=cancel_check,
            progress_callback=report_progress,
            placement_snapshot_callback=report_snapshot if placement_snapshot_callback is not None else None,
            **placement_options,
        )
        total_candidate_evaluations += result.candidate_evaluations
        result = NestingResult(
            sheets=result.sheets,
            unplaced_parts=tuple(
                UnplacedPart(order[item.part_index], item.code, item.message)
                for item in result.unplaced_parts
            ),
            candidate_evaluations=result.candidate_evaluations,
            layout_diagnostics=result.layout_diagnostics,
        )
        score = _objective(result)
        if best is None or score < best_score:
            best, best_score = result, score
    if consolidation_slot and best is not None:
        if cancel_check is not None and cancel_check():
            raise NestingCancelledError("Nesting optimization cancelled before global consolidation")
        repack_order = _sheet_consolidation_order(parts, best)
        repacked_parts = tuple(parts[index] for index in repack_order)
        strategy_index = len(strategies)

        def report_repack_progress(index: int, count: int) -> None:
            if progress_callback is not None:
                progress_callback(strategy_index * max(count, 1) + index, total)

        def report_repack_snapshot(index: int, count: int, sheets: tuple[tuple[object, ...], ...], evaluations: int) -> None:
            if placement_snapshot_callback is not None:
                placement_snapshot_callback(index, count, "sparse_sheet_first_global_repack", sheets, evaluations)

        repacked = nest_parts_multi_sheet(
            repacked_parts,
            cancel_check=cancel_check,
            progress_callback=report_repack_progress,
            placement_snapshot_callback=report_repack_snapshot if placement_snapshot_callback is not None else None,
            **placement_options,
        )
        total_candidate_evaluations += repacked.candidate_evaluations
        repacked = NestingResult(
            sheets=repacked.sheets,
            unplaced_parts=tuple(
                UnplacedPart(repack_order[item.part_index], item.code, item.message)
                for item in repacked.unplaced_parts
            ),
            candidate_evaluations=repacked.candidate_evaluations,
            layout_diagnostics=repacked.layout_diagnostics,
        )
        repacked_score = _objective(repacked)
        if repacked_score < best_score:
            best, best_score = repacked, repacked_score

    # Honor an approval that arrives just after the final strategy snapshot.
    if cancel_check is not None and cancel_check():
        raise NestingCancelledError("Nesting optimization cancelled before returning the best layout")
    if best is None:
        raise ValueError("No nesting optimization strategy was available")
    return NestingResult(
        sheets=best.sheets,
        unplaced_parts=best.unplaced_parts,
        candidate_evaluations=total_candidate_evaluations,
        layout_diagnostics=best.layout_diagnostics,
    )
