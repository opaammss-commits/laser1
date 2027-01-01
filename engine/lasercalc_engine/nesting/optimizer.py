"""Deterministic multi-start nesting optimization."""
from __future__ import annotations

from math import hypot
from random import Random
from typing import Callable, Sequence

from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.placement_engine import (
    DEFAULT_MAX_CANDIDATES_PER_PART,
    NestingAcceptedError,
    NestingCancelledError,
    NestingResult,
    UnplacedPart,
    nest_parts_multi_sheet,
)

DEFAULT_OPTIMIZATION_STRATEGIES = 12
MAX_OPTIMIZATION_STRATEGIES = 12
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


def _objective(result: NestingResult) -> tuple[float, ...]:
    waste = sum(sheet.waste_area_mm2 for sheet in result.sheets)
    envelope_area = 0.0
    occupied_height = 0.0
    for sheet in result.sheets:
        if not sheet.placements:
            continue
        min_x = min(item.bounds_mm[0] for item in sheet.placements)
        min_y = min(item.bounds_mm[1] for item in sheet.placements)
        max_x = max(item.bounds_mm[2] for item in sheet.placements)
        max_y = max(item.bounds_mm[3] for item in sheet.placements)
        envelope_area += (max_x - min_x) * (max_y - min_y)
        occupied_height += max_y - sheet.usable_bounds.min_y_mm
    return (
        float(len(result.unplaced_parts)),
        float(len(result.sheets)),
        waste,
        envelope_area,
        occupied_height,
        float(result.candidate_evaluations),
    )

def _strategies(parts: Sequence[PartGeometry]) -> tuple[tuple[str, tuple[int, ...]], ...]:
    metrics = tuple(_metrics(part) for part in parts)
    indices = tuple(range(len(parts)))
    area_order = tuple(sorted(indices, key=lambda i: (-metrics[i][0], -metrics[i][1], i)))
    perimeter_order = tuple(sorted(indices, key=lambda i: (-metrics[i][1], -metrics[i][0], i)))
    candidates = [
        ("source_order", indices),
        ("largest_area", area_order),
        ("longest_side", tuple(sorted(indices, key=lambda i: (-metrics[i][2], -metrics[i][0], i)))) ,
        ("perimeter", perimeter_order),
        ("compactness", tuple(sorted(indices, key=lambda i: (metrics[i][3], -metrics[i][0], i)))) ,
        ("smallest_area", tuple(sorted(indices, key=lambda i: (metrics[i][0], -metrics[i][1], i)))) ,
        ("shortest_side", tuple(sorted(indices, key=lambda i: (metrics[i][2], -metrics[i][0], i)))) ,
        ("thin_parts_first", tuple(sorted(indices, key=lambda i: (-metrics[i][3], -metrics[i][1], i)))) ,
        ("perimeter_first", tuple(sorted(indices, key=lambda i: (-metrics[i][1], metrics[i][0], i)))) ,
    ]
    # Deterministic perturb-and-restart variants explore neighborhoods that
    # pure size sorting cannot reach. A fixed seed keeps identical inputs reproducible.
    rng = Random(0xD3A4)
    for restart in range(3):
        base = list(area_order if restart != 1 else perimeter_order)
        swaps = max(1, len(base) // 8)
        for _ in range(swaps):
            if len(base) < 2:
                break
            left = rng.randrange(len(base))
            right = rng.randrange(len(base))
            base[left], base[right] = base[right], base[left]
        candidates.append((f"seeded_perturbation_{restart + 1}", tuple(base)))
    seen: set[tuple[int, ...]] = set()
    unique = []
    for name, order in candidates:
        if order not in seen:
            seen.add(order)
            unique.append((name, order))
    return tuple(unique)


def nest_parts_optimized(
    parts: tuple[PartGeometry, ...] | list[PartGeometry],
    *,
    max_optimization_strategies: int = DEFAULT_OPTIMIZATION_STRATEGIES,
    max_total_candidate_evaluations: int = DEFAULT_MAX_TOTAL_CANDIDATE_EVALUATIONS,
    cancel_check: Callable[[], bool] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    placement_snapshot_callback: Callable[[int, int, str, tuple[tuple[object, ...], ...]], None] | None = None,
    accept_check: Callable[[], str | None] | None = None,
    accept_finalize: Callable[[], str | None] | None = None,
    **placement_options: object,
) -> NestingResult:
    """Compare deterministic ordering heuristics under one aggregate search budget."""
    if not isinstance(parts, (tuple, list)) or any(not isinstance(part, PartGeometry) for part in parts):
        raise ValueError("parts must contain only validated PartGeometry values")
    if isinstance(max_optimization_strategies, bool) or not isinstance(max_optimization_strategies, int):
        raise ValueError("max_optimization_strategies must be an integer")
    if not 1 <= max_optimization_strategies <= MAX_OPTIMIZATION_STRATEGIES:
        raise ValueError(f"max_optimization_strategies must be in [1, {MAX_OPTIMIZATION_STRATEGIES}]")

    strategies = _strategies(parts)[:max_optimization_strategies]
    if isinstance(max_total_candidate_evaluations, bool) or not isinstance(max_total_candidate_evaluations, int):
        raise ValueError("max_total_candidate_evaluations must be an integer")
    minimum_budget = max(len(parts), 1) * len(strategies)
    if not minimum_budget <= max_total_candidate_evaluations <= MAX_TOTAL_CANDIDATE_EVALUATIONS:
        raise ValueError(
            f"max_total_candidate_evaluations must be between {minimum_budget} and "
            f"{MAX_TOTAL_CANDIDATE_EVALUATIONS}"
        )

    per_part_budget = max_total_candidate_evaluations // len(strategies) // max(len(parts), 1)
    requested_budget = placement_options.get("max_candidates_per_part", DEFAULT_MAX_CANDIDATES_PER_PART)
    if isinstance(requested_budget, bool) or not isinstance(requested_budget, int) or requested_budget < 1:
        raise ValueError("max_candidates_per_part must be a positive integer")
    placement_options["max_candidates_per_part"] = min(requested_budget, per_part_budget)

    best: NestingResult | None = None
    best_score: tuple[float, ...] | None = None
    completed_strategies: dict[str, NestingResult] = {}
    total_candidate_evaluations = 0
    total = max(len(parts), 1) * len(strategies)

    for strategy_index, (_name, order) in enumerate(strategies):
        if accept_check is not None:
            accepted_name = accept_check()
            if accepted_name in completed_strategies:
                finalized_name = accept_finalize() if accept_finalize is not None else accepted_name
                if finalized_name in completed_strategies:
                    # Return the exact completed strategy whose final snapshot
                    # the operator approved. Do not substitute another run.
                    return completed_strategies[finalized_name]
        if cancel_check is not None and cancel_check():
            raise NestingCancelledError("Nesting optimization cancelled between strategies")
        ordered_parts = tuple(parts[index] for index in order)

        def report_progress(index: int, count: int) -> None:
            if progress_callback is not None:
                progress_callback(strategy_index * max(count, 1) + index, total)

        def report_snapshot(index: int, count: int, sheets: tuple[tuple[object, ...], ...]) -> None:
            if placement_snapshot_callback is not None:
                placement_snapshot_callback(index, count, _name, sheets)

        try:
            result = nest_parts_multi_sheet(
                ordered_parts,
                cancel_check=cancel_check,
                progress_callback=report_progress,
                placement_snapshot_callback=report_snapshot if placement_snapshot_callback is not None else None,
                stop_check=(
                    lambda: accept_check() is not None and accept_check() != _name
                ) if accept_check is not None else None,
                **placement_options,
            )
        except NestingAcceptedError:
            accepted_name = (
                accept_finalize() if accept_finalize is not None
                else accept_check() if accept_check is not None
                else None
            )
            if accepted_name in completed_strategies:
                return completed_strategies[accepted_name]
            raise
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
        completed_strategies[_name] = result
        if best is None or _objective(result) < best_score:
            best, best_score = result, _objective(result)
        if accept_check is not None:
            accepted_name = accept_check()
            if accepted_name in completed_strategies:
                finalized_name = accept_finalize() if accept_finalize is not None else accepted_name
                if finalized_name in completed_strategies:
                    # The accepted preview is the final snapshot emitted by this
                    # completed strategy, so this result is its authoritative layout.
                    return completed_strategies[finalized_name]

    if accept_finalize is not None:
        accepted_name = accept_finalize()
        if accepted_name in completed_strategies:
            return completed_strategies[accepted_name]

    if best is None:
        raise ValueError("No nesting optimization strategy was available")
    return NestingResult(
        sheets=best.sheets,
        unplaced_parts=best.unplaced_parts,
        candidate_evaluations=total_candidate_evaluations,
        layout_diagnostics=best.layout_diagnostics,
    )
