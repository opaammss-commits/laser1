"""LaserCalc-owned 2D geometry primitives for the V3 nesting engine.

This first geometry-core slice converts supported ezdxf entities into bounded,
millimeter-normalized polylines. It deliberately does not infer part contours,
holes, cut/engrave operations, or placement candidates.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Iterable

from ezdxf.path import make_path

MAX_FLATTENED_POINTS = 100_000
MAX_COORDINATE_MM = 1_000_000_000_000.0


class GeometryNormalizationError(ValueError):
    """Raised when a DXF entity cannot be safely normalized for 2D nesting."""


@dataclass(frozen=True, slots=True)
class Point2D:
    x_mm: float
    y_mm: float


@dataclass(frozen=True, slots=True)
class NormalizedPath:
    """A single source entity flattened into WCS XY millimeter coordinates."""

    points: tuple[Point2D, ...]
    closed: bool
    entity_type: str
    source_handle: str | None
    tolerance_mm: float

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise GeometryNormalizationError("A normalized path requires at least two points")
        if self.closed and self.points[0] != self.points[-1]:
            raise GeometryNormalizationError("A closed normalized path must repeat its first point")


def _positive_finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GeometryNormalizationError(f"{label} must be a finite positive number")
    result = float(value)
    if not isfinite(result) or result <= 0.0:
        raise GeometryNormalizationError(f"{label} must be a finite positive number")
    return result


def _iter_vertices(entity: Any, drawing_tolerance: float) -> Iterable[Any]:
    try:
        path = make_path(entity)
        return path, path.flattening(distance=drawing_tolerance)
    except Exception as exc:
        raise GeometryNormalizationError(
            f"Unable to construct a 2D path from {entity.dxftype()}: {exc}"
        ) from exc


def normalize_dxf_entity(
    entity: Any,
    *,
    millimeters_per_unit: float,
    tolerance_mm: float,
    max_points: int = MAX_FLATTENED_POINTS,
) -> NormalizedPath:
    """Flatten one supported planar DXF entity into WCS XY millimeters.

    The conversion requires an explicit, resolved drawing-unit scale. It never
    guesses units, changes the source entity, or silently skips bad vertices.
    The tolerance is a maximum chord-deviation target expressed in millimeters.
    """
    scale = _positive_finite(millimeters_per_unit, "millimeters_per_unit")
    tolerance = _positive_finite(tolerance_mm, "tolerance_mm")
    if isinstance(max_points, bool) or not isinstance(max_points, int):
        raise GeometryNormalizationError("max_points must be an integer")
    if not 2 <= max_points <= MAX_FLATTENED_POINTS:
        raise GeometryNormalizationError(
            f"max_points must be between 2 and {MAX_FLATTENED_POINTS}"
        )

    drawing_tolerance = tolerance / scale
    path, vertices = _iter_vertices(entity, drawing_tolerance)
    points: list[Point2D] = []
    first_z: float | None = None
    z_tolerance = max(1e-8, drawing_tolerance * 1e-6)

    try:
        for vertex in vertices:
            x, y, z = float(vertex.x), float(vertex.y), float(vertex.z)
            if not all(isfinite(value) for value in (x, y, z)):
                raise GeometryNormalizationError("DXF path contains a non-finite coordinate")
            if first_z is None:
                first_z = z
            elif abs(z - first_z) > z_tolerance:
                raise GeometryNormalizationError(
                    "Non-planar geometry cannot be normalized into the 2D nesting plane"
                )

            x_mm, y_mm = x * scale, y * scale
            if (
                not isfinite(x_mm)
                or not isfinite(y_mm)
                or abs(x_mm) > MAX_COORDINATE_MM
                or abs(y_mm) > MAX_COORDINATE_MM
            ):
                raise GeometryNormalizationError(
                    f"Coordinate exceeds the safety limit ({MAX_COORDINATE_MM:g} mm)"
                )
            point = Point2D(x_mm, y_mm)
            if not points or point != points[-1]:
                if len(points) >= max_points:
                    raise GeometryNormalizationError(
                        f"Flattened path exceeds the point limit ({max_points})"
                    )
                points.append(point)
    except GeometryNormalizationError:
        raise
    except (AttributeError, TypeError, ValueError, OverflowError) as exc:
        raise GeometryNormalizationError(
            f"Invalid coordinates in {entity.dxftype()}: {exc}"
        ) from exc

    if len(points) < 2:
        raise GeometryNormalizationError(
            f"{entity.dxftype()} produced fewer than two distinct points"
        )

    closed = bool(path.is_closed)
    if closed and points[0] != points[-1]:
        if len(points) >= max_points:
            raise GeometryNormalizationError(
                f"Closed path exceeds the point limit ({max_points})"
            )
        points.append(points[0])

    handle_value = entity.dxf.get("handle")
    handle = str(handle_value) if handle_value is not None else None
    return NormalizedPath(
        points=tuple(points),
        closed=closed,
        entity_type=str(entity.dxftype()).upper(),
        source_handle=handle,
        tolerance_mm=tolerance,
    )
