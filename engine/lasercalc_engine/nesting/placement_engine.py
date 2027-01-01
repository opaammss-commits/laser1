"""Deterministic bounded greedy multi-sheet placement for Nesting V3.

This is a first complete placement baseline, not a claim of globally optimal
nesting. It searches stable edge-aligned candidate positions, validates every
candidate independently, and allocates another sheet only when existing sheets
cannot accept the next part within the configured search budget.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.placement_config import (
    PlacementSettingsError,
    SheetUsableBounds,
    build_sheet_usable_bounds,
    generate_rotation_angles,
    validate_part_spacing_mm,
)
from lasercalc_engine.nesting.placement_geometry import (
    PlacementGeometryError,
    PlacedPartGeometry,
    transform_part_geometry,
    validate_placement_candidate,
)


DEFAULT_MAX_CANDIDATES_PER_PART = 20_000
MAX_CANDIDATES_PER_PART = 100_000
MAX_CONTOUR_CANDIDATE_ORIGINS = 4_096
MAX_V3_BASELINE_ANCHORS = 256


class NestingCancelledError(RuntimeError):
    """Raised when a running nesting job is cooperatively cancelled."""


class NestingAcceptedError(RuntimeError):
    """Internal control-flow signal carrying the exact operator-approved snapshot."""

    def __init__(
        self,
        sheets: tuple[tuple[PlacedPartGeometry, ...], ...],
        candidate_evaluations: int = 0,
    ) -> None:
        super().__init__("Operator accepted the currently displayed nesting layout")
        self.sheets = sheets
        self.candidate_evaluations = candidate_evaluations


@dataclass(frozen=True, slots=True)
class SheetLayout:
    sheet_index: int
    usable_bounds: SheetUsableBounds
    placements: tuple[PlacedPartGeometry, ...]
    usable_area_mm2: float
    material_area_mm2: float
    waste_area_mm2: float


@dataclass(frozen=True, slots=True)
class UnplacedPart:
    part_index: int
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class LayoutValidationDiagnostic:
    sheet_index: int
    placement_index: int
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class NestingResult:
    sheets: tuple[SheetLayout, ...]
    unplaced_parts: tuple[UnplacedPart, ...]
    candidate_evaluations: int
    layout_diagnostics: tuple[LayoutValidationDiagnostic, ...] = ()

    @property
    def complete(self) -> bool:
        return not self.unplaced_parts and not self.layout_diagnostics


@dataclass(frozen=True, slots=True)
class _Candidate:
    placement: PlacedPartGeometry
    score: tuple[float, float, float, float, float]


def _outer_polygon(placement: PlacedPartGeometry) -> Polygon:
    return Polygon([(point.x_mm, point.y_mm) for point in placement.outer_points])


def _part_material_area(part: PartGeometry) -> float:
    return max(0.0, part.outer.area_mm2 - sum(void.area_mm2 for void in part.internal_voids))


def build_result_from_accepted_snapshot(
    sheets: tuple[tuple[PlacedPartGeometry, ...], ...],
    *,
    sheet_width_mm: float,
    sheet_height_mm: float,
    edge_margin_mm: float,
    spacing_mm: float,
    candidate_evaluations: int = 0,
) -> NestingResult:
    """Revalidate and freeze the exact immutable placement snapshot the operator saw."""
    bounds = build_sheet_usable_bounds(sheet_width_mm, sheet_height_mm, edge_margin_mm)
    spacing = validate_part_spacing_mm(spacing_mm)
    usable_area = bounds.width_mm * bounds.height_mm
    layouts: list[SheetLayout] = []
    diagnostics: list[LayoutValidationDiagnostic] = []
    for sheet_index, placements in enumerate(sheets):
        for placement_index, placement in enumerate(placements):
            peers = tuple(item for peer_index, item in enumerate(placements) if peer_index != placement_index)
            checked = validate_placement_candidate(
                placement, sheet_bounds=bounds, spacing_mm=spacing, placed_parts=peers
            )
            for diagnostic in checked.diagnostics:
                diagnostics.append(LayoutValidationDiagnostic(
                    sheet_index, placement_index, diagnostic.code, diagnostic.message
                ))
        material_area = sum(_part_material_area(item.source_part) for item in placements)
        layouts.append(SheetLayout(
            sheet_index=sheet_index,
            usable_bounds=bounds,
            placements=placements,
            usable_area_mm2=usable_area,
            material_area_mm2=material_area,
            waste_area_mm2=max(0.0, usable_area - material_area),
        ))
    return NestingResult(
        sheets=tuple(layouts),
        unplaced_parts=(),
        candidate_evaluations=candidate_evaluations,
        layout_diagnostics=tuple(diagnostics),
    )


def _edge_candidate_origins(
    bounds: SheetUsableBounds,
    placed: tuple[PlacedPartGeometry, ...],
    candidate_width: float,
    candidate_height: float,
    spacing: float,
) -> tuple[tuple[float, float], ...]:
    """Original V3 axis-aligned edge-anchor generator, retained for benchmarks."""
    xs = {bounds.min_x_mm}
    ys = {bounds.min_y_mm}
    for item in placed:
        min_x, min_y, max_x, max_y = item.bounds_mm
        xs.add(max_x + spacing)
        xs.add(min_x - candidate_width - spacing)
        ys.add(max_y + spacing)
        ys.add(min_y - candidate_height - spacing)
    return tuple(sorted(
        ((x, y) for x in xs for y in ys),
        key=lambda point: (point[1], point[0]),
    ))


def _project_to_segment(
    point_x: float,
    point_y: float,
    start_x: float,
    start_y: float,
    end_x: float,
    end_y: float,
) -> tuple[float, float, float, float] | None:
    dx = end_x - start_x
    dy = end_y - start_y
    length_squared = dx * dx + dy * dy
    if length_squared <= 1e-18:
        return None
    amount = max(0.0, min(1.0, ((point_x - start_x) * dx + (point_y - start_y) * dy) / length_squared))
    projected_x = start_x + amount * dx
    projected_y = start_y + amount * dy
    length = length_squared ** 0.5
    return projected_x, projected_y, -dy / length, dx / length


def _candidate_origins(
    bounds: SheetUsableBounds,
    placed: tuple[PlacedPartGeometry, ...],
    candidate_points: tuple[Point2D, ...],
    candidate_width: float,
    candidate_height: float,
    spacing: float,
) -> tuple[tuple[float, float], ...]:
    """Generate bottom-left, edge, and real contour-vertex alignment anchors.

    Vertex anchors are candidates only; the independent polygon validator remains
    authoritative for overlap, spacing, sheet bounds, and the no-hole rule.
    """
    # Preserve every V3 edge-anchor candidate as the first search tier.
    # V4 then adds contour contacts, so a bounded search never spends its
    # entire budget on new anchors before evaluating the proven baseline.
    all_baseline_origins = _edge_candidate_origins(
        bounds, placed, candidate_width, candidate_height, spacing
    )
    baseline_origins = tuple(
        (x, y) for x, y in all_baseline_origins
        if x >= bounds.min_x_mm - 1e-9
        and y >= bounds.min_y_mm - 1e-9
        and x + candidate_width <= bounds.max_x_mm + 1e-9
        and y + candidate_height <= bounds.max_y_mm + 1e-9
    )[:MAX_V3_BASELINE_ANCHORS]
    baseline_set = set(baseline_origins)
    origins: set[tuple[float, float]] = set(baseline_origins)
    candidate_min_x = min(point.x_mm for point in candidate_points)
    candidate_min_y = min(point.y_mm for point in candidate_points)
    normalized = tuple(
        (point.x_mm - candidate_min_x, point.y_mm - candidate_min_y)
        for point in candidate_points
    )
    for item in placed:
        if len(origins) >= MAX_CONTOUR_CANDIDATE_ORIGINS:
            break
        min_x, min_y, max_x, max_y = item.bounds_mm
        # Stable edge-aligned anchors retained as a low-cost fallback.
        origins.update({
            (max_x + spacing, min_y),
            (min_x, max_y + spacing),
            (min_x - candidate_width - spacing, min_y),
            (min_x, min_y - candidate_height - spacing),
            (max_x + spacing, max_y + spacing),
        })
        # Align actual contour vertices. The validator rejects all colliding
        # and under-spaced candidates, so concave boundaries remain safe.
        # Vertex-to-vertex anchors.
        pair_budget = 256
        pair_count = len(item.outer_points) * len(normalized)
        stride = max(1, (pair_count + pair_budget - 1) // pair_budget)
        for pair_index in range(0, pair_count, stride):
            existing_point = item.outer_points[pair_index // len(normalized)]
            local_x, local_y = normalized[pair_index % len(normalized)]
            origins.add((existing_point.x_mm - local_x - spacing, existing_point.y_mm - local_y))
            origins.add((existing_point.x_mm - local_x + spacing, existing_point.y_mm - local_y))
            origins.add((existing_point.x_mm - local_x, existing_point.y_mm - local_y - spacing))
            origins.add((existing_point.x_mm - local_x, existing_point.y_mm - local_y + spacing))
            if len(origins) >= MAX_CONTOUR_CANDIDATE_ORIGINS:
                break

        # Vertex-to-edge and edge-to-vertex contact anchors. These add
        # placements along slanted/concave boundaries that simple vertex
        # alignment cannot discover. Both normal offsets are proposed;
        # the geometry validator decides which side is actually collision-free.
        existing_edges = tuple(zip(item.outer_points, item.outer_points[1:]))
        candidate_edges = tuple(zip(normalized, normalized[1:]))
        edge_pair_budget = 256
        first_pair_count = len(existing_edges) * len(normalized)
        first_stride = max(1, (first_pair_count + edge_pair_budget - 1) // edge_pair_budget)
        for pair_index in range(0, first_pair_count, first_stride):
            edge_start, edge_end = existing_edges[pair_index // len(normalized)]
            local_x, local_y = normalized[pair_index % len(normalized)]
            projection = _project_to_segment(
                local_x, local_y,
                edge_start.x_mm, edge_start.y_mm,
                edge_end.x_mm, edge_end.y_mm,
            )
            if projection is not None:
                qx, qy, normal_x, normal_y = projection
                for side in (-1.0, 0.0, 1.0):
                    offset = side * spacing
                    origins.add((qx - local_x + normal_x * offset, qy - local_y + normal_y * offset))
            if len(origins) >= MAX_CONTOUR_CANDIDATE_ORIGINS:
                break

        second_pair_count = len(item.outer_points) * len(candidate_edges)
        second_stride = max(1, (second_pair_count + edge_pair_budget - 1) // edge_pair_budget)
        for pair_index in range(0, second_pair_count, second_stride):
            existing_point = item.outer_points[pair_index // len(candidate_edges)]
            edge_start, edge_end = candidate_edges[pair_index % len(candidate_edges)]
            projection = _project_to_segment(
                existing_point.x_mm, existing_point.y_mm,
                edge_start[0], edge_start[1], edge_end[0], edge_end[1],
            )
            if projection is not None:
                qx, qy, normal_x, normal_y = projection
                for side in (-1.0, 0.0, 1.0):
                    offset = side * spacing
                    origins.add((existing_point.x_mm - qx + normal_x * offset,
                                 existing_point.y_mm - qy + normal_y * offset))
            if len(origins) >= MAX_CONTOUR_CANDIDATE_ORIGINS:
                break
    # Discard anchors whose bounding box cannot fit on the usable sheet.
    # Keeping outside-sheet anchors wastes the bounded candidate budget on
    # placements that the authoritative validator will inevitably reject.
    valid_set = {
        (x, y) for x, y in origins
        if x >= bounds.min_x_mm - 1e-9
        and y >= bounds.min_y_mm - 1e-9
        and x + candidate_width <= bounds.max_x_mm + 1e-9
        and y + candidate_height <= bounds.max_y_mm + 1e-9
    }
    valid_baseline = tuple(point for point in baseline_origins if point in valid_set)
    additional = tuple(sorted(valid_set - baseline_set, key=lambda point: (point[1], point[0])))
    return valid_baseline + additional


def _find_best_candidate(
    part: PartGeometry,
    *,
    bounds: SheetUsableBounds,
    placed: tuple[PlacedPartGeometry, ...],
    angles: tuple[float, ...],
    spacing: float,
    max_candidates: int,
    candidate_generation_mode: str = "contour_vertex",
    cancel_check: Callable[[], bool] | None = None,
) -> tuple[PlacedPartGeometry | None, int, bool]:
    best: _Candidate | None = None
    evaluated = 0
    for angle in angles:
        rotated = transform_part_geometry(
            part, rotation_degrees=angle, offset_x_mm=0.0, offset_y_mm=0.0
        )
        min_x, min_y, max_x, max_y = rotated.bounds_mm
        width, height = max_x - min_x, max_y - min_y
        origins = (
            _edge_candidate_origins(bounds, placed, width, height, spacing)
            if candidate_generation_mode == "edge"
            else _candidate_origins(bounds, placed, rotated.outer_points, width, height, spacing)
        )
        for anchor_x, anchor_y in origins:
            if evaluated % 128 == 0 and cancel_check is not None and cancel_check():
                raise NestingCancelledError("Nesting job cancelled during candidate search")
            if evaluated >= max_candidates:
                return (best.placement if best else None), evaluated, True
            evaluated += 1
            candidate = transform_part_geometry(
                part,
                rotation_degrees=angle,
                offset_x_mm=anchor_x - min_x,
                offset_y_mm=anchor_y - min_y,
            )
            validation = validate_placement_candidate(
                candidate,
                sheet_bounds=bounds,
                spacing_mm=spacing,
                placed_parts=placed,
            )
            if not validation.valid:
                continue
            bx1, by1, bx2, by2 = candidate.bounds_mm
            # Compact toward the bottom-left, then use rotation as a stable tie-break.
            score = (by2, bx2, by1, bx1, angle)
            if best is None or score < best.score:
                best = _Candidate(candidate, score)
    return (best.placement if best else None), evaluated, False


def nest_parts_multi_sheet(
    parts: tuple[PartGeometry, ...] | list[PartGeometry],
    *,
    sheet_width_mm: float,
    sheet_height_mm: float,
    edge_margin_mm: float,
    spacing_mm: float,
    rotation_step_degrees: float,
    max_candidates_per_part: int = DEFAULT_MAX_CANDIDATES_PER_PART,
    cancel_check: Callable[[], bool] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    placement_snapshot_callback: Callable[[int, int, tuple[tuple[PlacedPartGeometry, ...], ...], int], None] | None = None,
    candidate_generation_mode: str = "contour_vertex",
) -> NestingResult:
    """Place parts in deterministic order across as many sheets as required.

    Parts are never placed in another part's void. The search is bounded per
    input part, and every accepted placement passes the same independent
    collision and sheet-boundary validator exposed by the geometry layer.
    """
    if not isinstance(parts, (tuple, list)):
        raise PlacementGeometryError("parts must be a tuple or list of PartGeometry values")
    if any(not isinstance(part, PartGeometry) for part in parts):
        raise PlacementGeometryError("Every input must be a validated PartGeometry")
    if isinstance(max_candidates_per_part, bool) or not isinstance(max_candidates_per_part, int):
        raise PlacementGeometryError("max_candidates_per_part must be an integer")
    if not 1 <= max_candidates_per_part <= MAX_CANDIDATES_PER_PART:
        raise PlacementGeometryError(
            f"max_candidates_per_part must be between 1 and {MAX_CANDIDATES_PER_PART}"
        )
    if candidate_generation_mode not in {"edge", "contour_vertex"}:
        raise PlacementGeometryError("candidate_generation_mode must be 'edge' or 'contour_vertex'")
    try:
        bounds = build_sheet_usable_bounds(sheet_width_mm, sheet_height_mm, edge_margin_mm)
        spacing = validate_part_spacing_mm(spacing_mm)
        angles = generate_rotation_angles(rotation_step_degrees)
    except PlacementSettingsError as exc:
        raise PlacementGeometryError(str(exc)) from exc

    working_sheets: list[list[PlacedPartGeometry]] = []
    unplaced: list[UnplacedPart] = []
    total_evaluations = 0

    for part_index, part in enumerate(parts):
        if cancel_check is not None and cancel_check():
            raise NestingCancelledError("Nesting job cancelled before placing next part")
        if progress_callback is not None:
            progress_callback(part_index, len(parts))
        part_start_evaluations = total_evaluations
        chosen: tuple[int, PlacedPartGeometry] | None = None
        exhausted = False
        for sheet_index, sheet_placements in enumerate(working_sheets):
            placement, evaluated, budget_exhausted = _find_best_candidate(
                part,
                bounds=bounds,
                placed=tuple(sheet_placements),
                angles=angles,
                spacing=spacing,
                max_candidates=max_candidates_per_part - (total_evaluations - part_start_evaluations),
                candidate_generation_mode=candidate_generation_mode,
                cancel_check=cancel_check,
            )
            total_evaluations += evaluated
            if placement is not None:
                chosen = (sheet_index, placement)
                break
            if budget_exhausted:
                exhausted = True
                break

        if chosen is None and not exhausted:
            placement, evaluated, budget_exhausted = _find_best_candidate(
                part,
                bounds=bounds,
                placed=(),
                angles=angles,
                spacing=spacing,
                max_candidates=max_candidates_per_part - (total_evaluations - part_start_evaluations),
                candidate_generation_mode=candidate_generation_mode,
                cancel_check=cancel_check,
            )
            total_evaluations += evaluated
            if placement is not None:
                working_sheets.append([placement])
                chosen = (len(working_sheets) - 1, placement)
            elif budget_exhausted:
                exhausted = True

        if chosen is not None:
            sheet_index, placement = chosen
            if sheet_index < len(working_sheets) and placement not in working_sheets[sheet_index]:
                working_sheets[sheet_index].append(placement)
            # Publish only actual, independently validated placements.
            # Immutable tuples ensure an emitted preview cannot be mutated later.
            if placement_snapshot_callback is not None:
                placement_snapshot_callback(
                    part_index + 1,
                    len(parts),
                    tuple(tuple(sheet) for sheet in working_sheets),
                    total_evaluations,
                )
        else:
            if exhausted:
                unplaced.append(UnplacedPart(
                    part_index, "search_budget_exhausted",
                    "Candidate search reached the configured per-part evaluation limit.",
                ))
            else:
                unplaced.append(UnplacedPart(
                    part_index, "part_does_not_fit",
                    "Part cannot fit within the usable sheet bounds at any permitted rotation.",
                ))

    layouts: list[SheetLayout] = []
    layout_diagnostics: list[LayoutValidationDiagnostic] = []
    usable_area = bounds.width_mm * bounds.height_mm
    for index, placements in enumerate(working_sheets):
        # Independent final validation: re-check each placement against the
        # complete set of its peers, not merely the incremental insertion order.
        for placement_index, placement in enumerate(placements):
            peers = tuple(
                item for peer_index, item in enumerate(placements)
                if peer_index != placement_index
            )
            final_check = validate_placement_candidate(
                placement, sheet_bounds=bounds, spacing_mm=spacing,
                placed_parts=peers,
            )
            for diagnostic in final_check.diagnostics:
                layout_diagnostics.append(LayoutValidationDiagnostic(
                    index, placement_index, diagnostic.code, diagnostic.message,
                ))
        material_area = sum(_part_material_area(item.source_part) for item in placements)
        waste_area = max(0.0, usable_area - material_area)
        layouts.append(SheetLayout(
            sheet_index=index,
            usable_bounds=bounds,
            placements=tuple(placements),
            usable_area_mm2=usable_area,
            material_area_mm2=material_area,
            waste_area_mm2=waste_area,
        ))
    return NestingResult(
        tuple(layouts), tuple(unplaced), total_evaluations,
        tuple(layout_diagnostics),
    )
