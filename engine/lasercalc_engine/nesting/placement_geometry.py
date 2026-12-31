"""Conservative placement transforms and collision validation for Nesting V3.

The outer contour is deliberately treated as a solid obstacle, including its
interior voids. This prevents hole nesting by construction. Shapely objects are
kept private; the public API exposes only LaserCalc-owned immutable dataclasses.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from math import cos, isfinite, radians, sin

from shapely.affinity import rotate, translate
from shapely.geometry import Polygon

from lasercalc_engine.nesting.grouping import PartGeometry, PartOperationPath
from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.placement_config import (
    PlacementSettingsError,
    SheetUsableBounds,
    validate_part_spacing_mm,
)


class PlacementGeometryError(ValueError):
    """Raised when a placement transform or geometry is invalid."""


@dataclass(frozen=True, slots=True)
class PlacedPartGeometry:
    """A transformed part, represented only with LaserCalc-owned coordinates."""

    source_part: PartGeometry
    rotation_degrees: float
    offset_x_mm: float
    offset_y_mm: float
    outer_points: tuple[Point2D, ...]
    internal_voids: tuple[tuple[Point2D, ...], ...]
    operation_paths: tuple[PartOperationPath, ...]
    bounds_mm: tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class PlacementDiagnostic:
    code: str
    message: str
    other_part_index: int | None = None


@dataclass(frozen=True, slots=True)
class PlacementValidationResult:
    valid: bool
    diagnostics: tuple[PlacementDiagnostic, ...]


def _finite(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PlacementGeometryError(f"{name} must be a finite number")
    result = float(value)
    if not isfinite(result):
        raise PlacementGeometryError(f"{name} must be a finite number")
    return result


def _polygon(points: tuple[Point2D, ...]) -> Polygon:
    shape = Polygon([(point.x_mm, point.y_mm) for point in points])
    if shape.is_empty or not shape.is_valid or shape.area <= 0:
        raise PlacementGeometryError("Part outer contour is not a valid positive-area polygon")
    return shape


def _transform_points(points: tuple[Point2D, ...], angle: float, x: float, y: float) -> tuple[Point2D, ...]:
    # Explicit coordinate transform avoids exposing Shapely geometry in the API.
    theta = radians(angle)
    c, s = cos(theta), sin(theta)
    result = []
    for point in points:
        rx = point.x_mm * c - point.y_mm * s + x
        ry = point.x_mm * s + point.y_mm * c + y
        if not isfinite(rx) or not isfinite(ry):
            raise PlacementGeometryError("Placement transform produced non-finite coordinates")
        result.append(Point2D(rx, ry))
    return tuple(result)


def transform_part_geometry(
    part: PartGeometry,
    *,
    rotation_degrees: float,
    offset_x_mm: float,
    offset_y_mm: float,
) -> PlacedPartGeometry:
    """Rotate about the global origin, then translate by the requested offset."""
    angle = _finite(rotation_degrees, "rotation_degrees")
    x = _finite(offset_x_mm, "offset_x_mm")
    y = _finite(offset_y_mm, "offset_y_mm")
    if not 0.0 <= angle < 360.0:
        raise PlacementGeometryError("rotation_degrees must be in [0, 360)")
    if not isinstance(part, PartGeometry):
        raise PlacementGeometryError("Placement requires a validated PartGeometry")

    outer_points = _transform_points(part.outer.points, angle, x, y)
    outer_shape = _polygon(outer_points)
    void_points = tuple(
        _transform_points(void.points, angle, x, y)
        for void in part.internal_voids
    )
    # A void must remain within its owning outer contour. It is carried forward
    # as metadata, but collision tests intentionally use the filled outer shape.
    for points in void_points:
        void_shape = _polygon(points)
        if not outer_shape.contains(void_shape):
            raise PlacementGeometryError("Internal void is not strictly contained by its owning part")
    operation_paths = tuple(
        replace(operation, points=_transform_points(operation.points, angle, x, y))
        for operation in part.operation_paths
    )
    bounds = tuple(float(value) for value in outer_shape.bounds)
    return PlacedPartGeometry(
        source_part=part,
        rotation_degrees=angle,
        offset_x_mm=x,
        offset_y_mm=y,
        outer_points=outer_points,
        internal_voids=void_points,
        operation_paths=operation_paths,
        bounds_mm=(bounds[0], bounds[1], bounds[2], bounds[3]),
    )


def validate_placement_candidate(
    candidate: PlacedPartGeometry,
    *,
    sheet_bounds: SheetUsableBounds,
    spacing_mm: float,
    placed_parts: tuple[PlacedPartGeometry, ...] = (),
) -> PlacementValidationResult:
    """Check sheet containment and conservative spacing against placed parts.

    The solid outer polygon is used for collision checks. Its internal voids are
    not subtracted, so another part can never be nested inside a hole.
    """
    try:
        spacing = validate_part_spacing_mm(spacing_mm)
    except PlacementSettingsError as exc:
        raise PlacementGeometryError(str(exc)) from exc

    if not isinstance(candidate, PlacedPartGeometry):
        raise PlacementGeometryError("candidate must be PlacedPartGeometry")
    if not isinstance(sheet_bounds, SheetUsableBounds):
        raise PlacementGeometryError("sheet_bounds must be SheetUsableBounds")
    sheet_values = (
        sheet_bounds.min_x_mm, sheet_bounds.min_y_mm,
        sheet_bounds.max_x_mm, sheet_bounds.max_y_mm,
    )
    if (
        any(not isfinite(value) for value in sheet_values)
        or sheet_bounds.min_x_mm >= sheet_bounds.max_x_mm
        or sheet_bounds.min_y_mm >= sheet_bounds.max_y_mm
    ):
        raise PlacementGeometryError("sheet_bounds must describe a finite positive-area rectangle")

    candidate_shape = _polygon(candidate.outer_points)
    min_x, min_y, max_x, max_y = candidate_shape.bounds
    diagnostics: list[PlacementDiagnostic] = []
    epsilon = 1e-8
    if (
        min_x < sheet_bounds.min_x_mm - epsilon
        or min_y < sheet_bounds.min_y_mm - epsilon
        or max_x > sheet_bounds.max_x_mm + epsilon
        or max_y > sheet_bounds.max_y_mm + epsilon
    ):
        diagnostics.append(PlacementDiagnostic(
            "outside_sheet_bounds",
            "Part extends beyond the sheet's usable area or configured edge margin.",
        ))

    for index, existing in enumerate(placed_parts):
        if not isinstance(existing, PlacedPartGeometry):
            raise PlacementGeometryError("placed_parts must contain PlacedPartGeometry values")
        existing_shape = _polygon(existing.outer_points)
        intersection_area = candidate_shape.intersection(existing_shape).area
        if intersection_area > epsilon:
            diagnostics.append(PlacementDiagnostic(
                "part_overlap",
                "Part outer material envelopes overlap; internal voids are forbidden placement areas.",
                index,
            ))
        elif spacing > 0.0 and candidate_shape.distance(existing_shape) + epsilon < spacing:
            diagnostics.append(PlacementDiagnostic(
                "insufficient_part_spacing",
                f"Parts must be separated by at least {spacing:g} mm.",
                index,
            ))

    return PlacementValidationResult(not diagnostics, tuple(diagnostics))
