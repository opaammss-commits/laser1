"""Deterministic multi-start nesting optimization."""
from __future__ import annotations

from math import hypot
from typing import Callable, Sequence

from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.placement_engine import (
    DEFAULT_MAX_CANDIDATES_PER_PART,\n    NestingCancelledError, NestingResult, UnplacedPart, nest_parts_multi_sheet,
)

DEFAULT_OPTIMIZATION_STRATEGIES = 5
MAX_OPTIMIZATION_STRATEGIES = 5\nDEFAULT_MAX_TOTAL_CANDIDATE_EVALUATIONS = 2_000_000\nMAX_TOTAL_CANDIDATE_EVALUATIONS = 20_000_000


def _metrics(part: PartGeometry) -> tuple[float, float, float, float]:
    bounds = part.outer.bounds_mm
    width = max(0.0, bounds[2] - bounds[0])
    height = max(0.0, bounds[3] - bounds[1])
    area = max(0.0, part.outer.area_mm2 - sum(v.area_mm2 for v in part.internal_voids))
    points = part.outer.points
    perimeter = sum(hypot(b.x_mm - a.x_mm, b.y_mm - a.y_mm) for a, b in zip(points, points[1:]))
    return area, perimeter, max(width, height), max(width, height) / max(min(width, height), 1e-9)


def _objective(result: NestingResult) -> tuple[float, ...]:
    waste = sum(sheet.waste_area_mm2 for sheet in result.sheets)
    height = sum(max((p.bounds_mm[3] - sheet.usable_bounds.min_y_mm for p in sheet.placements), default=0.0) for sheet in result.sheets)
    return (float(len(result.unplaced_parts)), float(len(result.sheets)), waste, height, float(result.candidate_evaluations))


def _strategies(parts: Sequence[PartGeometry]) -> tuple[tuple[str, tuple[int, ...]], ...]:
    metrics = tuple(_metrics(part) for part in parts)
    indices = tuple(range(len(parts)))
    candidates = (
        ("source_order", indices),
        ("largest_area", tuple(sorted(indices, key=lambda i: (-metrics[i][0], -metrics[i][1], i)))),
        ("longest_side", tuple(sorted(indices, key=lambda i: (-metrics[i][2], -metrics[i][0], i)))),
        ("perimeter", tuple(sorted(indices, key=lambda i: (-metrics[i][1], -metrics[i][0], i)))),
        ("compactness", tuple(sorted(indices, key=lambda i: (metrics[i][3], -metrics[i][0], i)))),
    )
    seen: set[tuple[int, ...]] = set()
    result = []
    for name, order in candidates:
        if order not in seen:
            seen.add(order)
            result.append((name, order))
    return tuple(result)


def nest_parts_optimized(
    parts: tuple[PartGeometry, ...] | list[PartGeometry],
    *,
    max_optimization_strategies: int = DEFAULT_OPTIMIZATION_STRATEGIES,
    cancel_check: Callable[[], bool] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    **placement_options: object,
) -> NestingResult:
    """Compare deterministic ordering heuristics under bounded per-run budgets."""
    if not isinstance(parts, (tuple, list)) or any(not isinstance(p, PartGeometry) for p in parts):
        raise ValueError("parts must contain only validated PartGeometry values")
    if isinstance(max_optimization_strategies, bool) or not isinstance(max_optimization_strategies, int):
        raise ValueError("max_optimization_strategies must be an integer")
    if not 1 <= max_optimization_strategies <= MAX_OPTIMIZATION_STRATEGIES:
        raise ValueError(f"max_optimization_strategies must be in [1, {MAX_OPTIMIZATION_STRATEGIES}]")

    strategies = _strategies(parts)[:max_optimization_strategies]
    best: NestingResult | None = None
    best_score: tuple[float, ...] | None = None
    total = max(len(parts), 1) * len(strategies)

    for strategy_index, (_name, order) in enumerate(strategies):
        if cancel_check is not None and cancel_check():
            raise NestingCancelledError("Nesting optimization cancelled between strategies")
        ordered = tuple(parts[index] for index in order)

        def report_progress(index: int, count: int) -> None:
            if progress_callback is not None:
                progress_callback(strategy_index * max(count, 1) + index, total)

        result = nest_parts_multi_sheet(
            ordered, cancel_check=cancel_check,
            progress_callback=report_progress, **placement_options,
        )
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

    if best is None:
        raise ValueError("No nesting optimization strategy was available")
    return best
