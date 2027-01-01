"""Deterministic bounded greedy multi-sheet placement for Nesting V3.

This is a first complete placement baseline, not a claim of globally optimal
nesting. It searches stable edge-aligned candidate positions, validates every
candidate independently, and allocates another sheet only when existing sheets
cannot accept the next part within the configured search budget.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pyclipper
from shapely.geometry import Polygon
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


class NestingCancelledError(RuntimeError):
    """Raised when a running nesting job is cooperatively cancelled."""


class NestingAcceptedError(RuntimeError):
    """Raised to stop a later strategy after an earlier snapshot was approved."""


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
    score: tuple[float, float, float, float, float, float]


def _outer_polygon(placement: PlacedPartGeometry) -> Polygon:
    return Polygon([(point.x_mm, point.y_mm) for point in placement.outer_points])


def _part_material_area(part: PartGeometry) -> float:
    return max(0.0, part.outer.area_mm2 - sum(void.area_mm2 for void in part.internal_voids))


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
    origins: set[tuple[float, float]] = {(bounds.min_x_mm, bounds.min_y_mm)}
    candidate_min_x = min(point.x_mm for point in candidate_points)
    candidate_min_y = min(point.y_mm for point in candidate_points)
    normalized = tuple(
        (point.x_mm - candidate_min_x, point.y_mm - candidate_min_y)
        for point in candidate_points
    )
    for item_index, item in enumerate(placed):
        min_x, min_y, max_x, max_y = item.bounds_mm
        # Stable edge-aligned anchors retained as a low-cost fallback.
        origins.update({
            (max_x + spacing, min_y),
            (min_x, max_y + spacing),
            (min_x - candidate_width - spacing, min_y),
            (min_x, min_y - candidate_height - spacing),
            (max_x + spacing, max_y + spacing),
        })

        # No-fit polygon (NFP): forbidden translations are the Minkowski sum
        # of the stationary contour and the reflected moving contour. Generate
        # candidates from the expanded NFP boundary, then let the independent
        # Shapely validator make the final decision. The outer contour is used
        # as a solid polygon, so holes can never become placement space.
        # NFP work is focused on a bounded recent frontier. All placements,
        # including older ones, are still checked by the independent validator.
        if item_index < max(0, len(placed) - 8):
            continue
        scale = 10_000
        nfp_vertex_limit = 64

        def sample_vertices(points):
            values = points[:-1] if len(points) > 1 and points[0] == points[-1] else points
            stride = max(1, (len(values) + nfp_vertex_limit - 1) // nfp_vertex_limit)
            sampled = values[::stride]
            return sampled if len(sampled) >= 3 else values

        stationary_points = sample_vertices(item.outer_points)
        moving_points = sample_vertices(normalized)
        stationary = [
            (round(point.x_mm * scale), round(point.y_mm * scale))
            for point in stationary_points
        ]
        reflected_moving = [
            (-round(local_x * scale), -round(local_y * scale))
            for local_x, local_y in moving_points
        ]
        try:
            forbidden = pyclipper.MinkowskiSum(
                reflected_moving, stationary, True
            )
            if forbidden and spacing > 0:
                offsetter = pyclipper.PyclipperOffset(2.0, max(1.0, scale * 0.0001))
                offsetter.AddPaths(forbidden, pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
                forbidden = offsetter.Execute(round(spacing * scale))
            nfp_points = [
                (x_scaled, y_scaled)
                for contour in forbidden
                for x_scaled, y_scaled in contour
            ]
            nfp_stride = max(1, (len(nfp_points) + 255) // 256)
            for x_scaled, y_scaled in nfp_points[::nfp_stride]:
                origins.add((x_scaled / scale, y_scaled / scale))
        except (pyclipper.ClipperException, OverflowError, ValueError):
            # Keep deterministic vertex/edge anchors as a safe fallback. Every
            # candidate is still checked by validate_placement_candidate.
            pass

        # Also retain sampled direct vertex alignments as a fallback for
        # degenerate or highly detailed contours where clipping may fail.
        pair_budget = 512
        pair_count = len(item.outer_points) * len(normalized)
        stride = max(1, (pair_count + pair_budget - 1) // pair_budget)
        pair_index = 0
        for existing_point in item.outer_points:
            for local_x, local_y in normalized:
                if pair_index % stride == 0:
                    origins.add((existing_point.x_mm - local_x - spacing, existing_point.y_mm - local_y))
                    origins.add((existing_point.x_mm - local_x + spacing, existing_point.y_mm - local_y))
                    origins.add((existing_point.x_mm - local_x, existing_point.y_mm - local_y - spacing))
                    origins.add((existing_point.x_mm - local_x, existing_point.y_mm - local_y + spacing))
                pair_index += 1
    valid_range = tuple(
        (x, y) for x, y in origins
        if x >= bounds.min_x_mm - candidate_width - spacing
        and y >= bounds.min_y_mm - candidate_height - spacing
        and x <= bounds.max_x_mm + spacing
        and y <= bounds.max_y_mm + spacing
    )
    if placed:
        placed_min_x = min(item.bounds_mm[0] for item in placed)
        placed_min_y = min(item.bounds_mm[1] for item in placed)
        placed_max_x = max(item.bounds_mm[2] for item in placed)
        placed_max_y = max(item.bounds_mm[3] for item in placed)
    else:
        placed_min_x = placed_min_y = placed_max_x = placed_max_y = 0.0

    def estimated_envelope_score(point: tuple[float, float]) -> tuple[float, float, float, float, float]:
        x, y = point
        min_x = min(placed_min_x, x) if placed else x
        min_y = min(placed_min_y, y) if placed else y
        max_x = max(placed_max_x, x + candidate_width) if placed else x + candidate_width
        max_y = max(placed_max_y, y + candidate_height) if placed else y + candidate_height
        return (
            (max_x - min_x) * (max_y - min_y),
            max_y,
            max_x,
            y,
            x,
        )

    # Evaluate the most compact-looking candidates first so a bounded search
    # budget is spent on useful placements rather than merely low Y coordinates.
    return tuple(sorted(set(valid_range), key=estimated_envelope_score))


def _find_best_candidate(
    part: PartGeometry,
    *,
    bounds: SheetUsableBounds,
    placed: tuple[PlacedPartGeometry, ...],
    angles: tuple[float, ...],
    spacing: float,
    max_candidates: int,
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
        origins = _candidate_origins(bounds, placed, rotated.outer_points, width, height, spacing)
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
            if placed:
                envelope_min_x = min(item.bounds_mm[0] for item in placed)
                envelope_min_y = min(item.bounds_mm[1] for item in placed)
                envelope_max_x = max([bx2, *(item.bounds_mm[2] for item in placed)])
                envelope_max_y = max([by2, *(item.bounds_mm[3] for item in placed)])
                envelope_min_x = min(envelope_min_x, bx1)
                envelope_min_y = min(envelope_min_y, by1)
            else:
                envelope_min_x, envelope_min_y = bx1, by1
                envelope_max_x, envelope_max_y = bx2, by2
            envelope_area = (envelope_max_x - envelope_min_x) * (envelope_max_y - envelope_min_y)
            # Prefer the smallest occupied envelope, then bottom-left stability.
            score = (envelope_area, envelope_max_y, envelope_max_x, by1, bx1, angle)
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
    placement_snapshot_callback: Callable[[int, int, tuple[tuple[PlacedPartGeometry, ...], ...]], None] | None = None,
    stop_check: Callable[[], bool] | None = None,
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
        if stop_check is not None and stop_check():
            raise NestingAcceptedError("Nesting stopped because an earlier complete layout was approved")
        if cancel_check is not None and cancel_check():
            raise NestingCancelledError("Nesting job cancelled before placing next part")
        if progress_callback is not None:
            progress_callback(part_index, len(parts))
        part_start_evaluations = total_evaluations
        chosen: tuple[int, PlacedPartGeometry] | None = None
        exhausted = False
        # Reserve enough evaluations to test every permitted rotation on a
        # fresh sheet. Exhausting the search on occupied sheets must never
        # prevent a part that fits a new sheet from being placed.
        new_sheet_reserve = min(max_candidates_per_part, max(1, len(angles)))
        existing_sheet_budget = max(0, max_candidates_per_part - new_sheet_reserve)
        for sheet_index, sheet_placements in enumerate(working_sheets):
            remaining_existing_budget = existing_sheet_budget - (total_evaluations - part_start_evaluations)
            if remaining_existing_budget <= 0:
                exhausted = True
                break
            placement, evaluated, budget_exhausted = _find_best_candidate(
                part,
                bounds=bounds,
                placed=tuple(sheet_placements),
                angles=angles,
                spacing=spacing,
                max_candidates=remaining_existing_budget,
                cancel_check=cancel_check,
            )
            total_evaluations += evaluated
            if placement is not None:
                chosen = (sheet_index, placement)
                break
            if budget_exhausted:
                exhausted = True
                break

        if chosen is None:
            remaining_part_budget = max_candidates_per_part - (total_evaluations - part_start_evaluations)
            new_sheet_budget = max(new_sheet_reserve, remaining_part_budget)
            placement, evaluated, budget_exhausted = _find_best_candidate(
                part,
                bounds=bounds,
                placed=(),
                angles=angles,
                spacing=spacing,
                max_candidates=new_sheet_budget,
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
