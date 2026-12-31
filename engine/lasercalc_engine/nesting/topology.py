"""Polygon topology validation for independently supplied closed contours.

This module validates one contour at a time. It intentionally does not infer
part grouping or interpret nested contours as usable placement regions.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from shapely.geometry import Polygon
from shapely.validation import explain_validity

from lasercalc_engine.nesting.geometry import NormalizedPath, Point2D


class GeometryTopologyError(ValueError):
    """Raised when a normalized path is not a safe simple polygon contour."""


@dataclass(frozen=True, slots=True)
class ValidatedContour:
    """Third-party-library-independent summary of one validated contour."""

    points: tuple[Point2D, ...]
    area_mm2: float
    bounds_mm: tuple[float, float, float, float]
    source_entity_type: str
    source_handle: str | None
    source_layer: str = "0"
    source_color_index: int | None = None
    source_true_color: int | None = None
    source_index: int | None = None
    source_file_name: str | None = None
    instance_path: tuple[str, ...] = ()


def validate_closed_contour(path: NormalizedPath) -> ValidatedContour:
    """Validate one closed ring without guessing its part/hole relationship.

    The input ring is treated as a standalone contour. Containment relationships
    between multiple rings are deliberately left to a later, explicit grouping
    stage; no ring is converted into a placement region for another part.
    """
    if not path.closed:
        raise GeometryTopologyError("Open paths cannot be accepted as closed part contours")
    if len(path.points) < 4 or path.points[0] != path.points[-1]:
        raise GeometryTopologyError("Closed contour must contain at least three vertices and a closing point")

    coordinates = [(point.x_mm, point.y_mm) for point in path.points]
    if any(not isfinite(value) for point in coordinates for value in point):
        raise GeometryTopologyError("Contour contains non-finite coordinates")
    if len(set(coordinates[:-1])) < 3:
        raise GeometryTopologyError("Contour must contain at least three distinct vertices")

    try:
        polygon = Polygon(coordinates)
        if polygon.is_empty:
            raise GeometryTopologyError("Contour produced an empty polygon")
        if not polygon.is_valid:
            raise GeometryTopologyError(
                "Invalid contour topology: " + explain_validity(polygon)
            )
        area = float(polygon.area)
        bounds = tuple(float(value) for value in polygon.bounds)
    except GeometryTopologyError:
        raise
    except Exception as exc:
        raise GeometryTopologyError(f"Unable to validate contour topology: {exc}") from exc

    if not isfinite(area) or area <= 0.0:
        raise GeometryTopologyError("Contour must enclose a finite, positive area")
    if len(bounds) != 4 or not all(isfinite(value) for value in bounds):
        raise GeometryTopologyError("Contour has invalid or non-finite bounds")

    return ValidatedContour(
        points=path.points,
        area_mm2=area,
        bounds_mm=(bounds[0], bounds[1], bounds[2], bounds[3]),
        source_entity_type=path.entity_type,
        source_handle=path.source_handle,
    )
