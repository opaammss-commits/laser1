"""Geometric path-length measurement for supported 2D DXF entities.

Lengths are reported in source drawing units and, when units are resolved,
also in millimeters. No geometry is modified and block references are not
expanded in this stage.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from math import atan, cos, hypot, pi, sin, sqrt
from pathlib import Path
from typing import Any, Callable

from lasercalc_engine.dxf.entities import _entity_geometry
from lasercalc_engine.dxf.metadata import (
    DEFAULT_MAX_FILE_BYTES,
    DxfImportError,
    DxfUnit,
    _load_document,
    resolve_insunits,
)

DEFAULT_MAX_ENTITIES = 250_000
DEFAULT_SPLINE_TOLERANCE = 0.01


@dataclass(frozen=True)
class DxfPathMeasurement:
    source_index: int
    handle: str | None
    entity_type: str
    layer: str
    length_drawing_units: float | None
    length_mm: float | None
    method: str | None
    tolerance_drawing_units: float | None
    warning: str | None


@dataclass(frozen=True)
class DxfLayerLength:
    layer: str
    path_count: int
    total_length_drawing_units: float
    total_length_mm: float | None


@dataclass(frozen=True)
class DxfMeasurementReport:
    file_name: str
    unit: DxfUnit
    entity_count: int
    measured_path_count: int
    total_length_drawing_units: float
    total_length_mm: float | None
    by_layer: tuple[DxfLayerLength, ...]
    measurements: tuple[DxfPathMeasurement, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _distance2(a: tuple[float, float], b: tuple[float, float]) -> float:
    return hypot(b[0] - a[0], b[1] - a[1])


def _bulge_segment_length(
    start: tuple[float, float],
    end: tuple[float, float],
    bulge: float,
) -> float:
    chord = _distance2(start, end)
    if chord == 0.0:
        return 0.0
    if abs(bulge) < 1e-14:
        return chord
    magnitude = abs(bulge)
    return chord * (1.0 + magnitude * magnitude) * atan(magnitude) / magnitude


def _polyline_length(
    vertices: tuple[tuple[float, float, float], ...],
    closed: bool,
) -> float:
    if len(vertices) < 2:
        return 0.0
    segment_count = len(vertices) if closed else len(vertices) - 1
    total = 0.0
    for index in range(segment_count):
        current = vertices[index]
        following = vertices[(index + 1) % len(vertices)]
        total += _bulge_segment_length(
            (current[0], current[1]),
            (following[0], following[1]),
            current[2],
        )
    return total


def _adaptive_simpson(
    function: Callable[[float], float],
    start: float,
    end: float,
    tolerance: float,
    max_depth: int = 20,
) -> float:
    if end <= start:
        return 0.0

    def simpson(a: float, b: float, fa: float, fm: float, fb: float) -> float:
        return (b - a) * (fa + 4.0 * fm + fb) / 6.0

    midpoint = (start + end) / 2.0
    fa, fm, fb = function(start), function(midpoint), function(end)
    whole = simpson(start, end, fa, fm, fb)

    def recurse(
        a: float,
        b: float,
        f_a: float,
        f_m: float,
        f_b: float,
        estimate: float,
        epsilon: float,
        depth: int,
    ) -> float:
        mid = (a + b) / 2.0
        left_mid, right_mid = (a + mid) / 2.0, (mid + b) / 2.0
        f_lm, f_rm = function(left_mid), function(right_mid)
        left = simpson(a, mid, f_a, f_lm, f_m)
        right = simpson(mid, b, f_m, f_rm, f_b)
        delta = left + right - estimate
        if depth <= 0 or abs(delta) <= 15.0 * epsilon:
            return left + right + delta / 15.0
        return recurse(a, mid, f_a, f_lm, f_m, left, epsilon / 2.0, depth - 1) + recurse(
            mid, b, f_m, f_rm, f_b, right, epsilon / 2.0, depth - 1
        )

    return recurse(start, end, fa, fm, fb, whole, tolerance, max_depth)


def _ellipse_length(geometry: dict[str, Any], tolerance: float) -> float:
    major = geometry["major_axis"]
    a = sqrt(sum(component * component for component in major))
    ratio = float(geometry["ratio"])
    if a <= 0.0 or ratio <= 0.0:
        raise ValueError("Ellipse has a non-positive major axis or ratio")
    b = a * ratio
    start = float(geometry["start_parameter"])
    end = float(geometry["end_parameter"])
    while end < start:
        end += 2.0 * pi
    if end - start > 2.0 * pi + 1e-9:
        raise ValueError("Ellipse parameter interval exceeds one revolution")
    speed = lambda angle: sqrt((a * sin(angle)) ** 2 + (b * cos(angle)) ** 2)
    return _adaptive_simpson(speed, start, end, tolerance)


def _planar_line_length(geometry: dict[str, Any]) -> float:
    start = geometry["start"]
    end = geometry["end"]
    if abs(start[2] - end[2]) > 1e-9:
        raise ValueError("Non-planar LINE is not supported for 2D laser path totals")
    return hypot(end[0] - start[0], end[1] - start[1])


def _measure_entity(entity: Any, tolerance: float) -> tuple[float | None, str | None, float | None, str | None]:
    kind = str(entity.dxftype()).upper()
    coordinate_system, geometry = _entity_geometry(entity)

    if kind == "LINE" and geometry is not None:
        return _planar_line_length(geometry), "exact", None, None
    if kind == "CIRCLE" and geometry is not None:
        return 2.0 * pi * geometry["radius"], "exact", None, None
    if kind == "ARC" and geometry is not None:
        sweep = (geometry["end_angle_degrees"] - geometry["start_angle_degrees"]) % 360.0
        return geometry["radius"] * sweep * pi / 180.0, "exact", None, None
    if kind in {"LWPOLYLINE", "POLYLINE"} and geometry is not None:
        if kind == "POLYLINE" and not bool(entity.is_2d_polyline):
            return None, None, None, "3D POLYLINE is not supported for 2D laser path totals"
        vertices = geometry["vertices_xy_bulge"]
        return (
            _polyline_length(vertices, bool(geometry["closed"])),
            "exact",
            None,
            None,
        )
    if kind == "ELLIPSE" and geometry is not None:
        return (
            _ellipse_length(geometry, max(tolerance * 0.01, 1e-10)),
            "adaptive_simpson",
            tolerance,
            None,
        )
    if kind == "SPLINE":
        points = tuple(entity.flattening(distance=tolerance))
        if len(points) < 2:
            return 0.0, "adaptive_flattening", tolerance, None
        z_values = [float(point.z) for point in points]
        if max(z_values) - min(z_values) > 1e-9:
            return None, None, None, "Non-planar SPLINE is not supported for 2D laser path totals"
        length = sum(
            hypot(
                float(b.x) - float(a.x),
                float(b.y) - float(a.y),
            )
            for a, b in zip(points, points[1:])
        )
        return length, "adaptive_flattening", tolerance, None
    if kind == "INSERT":
        return None, None, None, "Block reference is recorded but not expanded in this stage"
    return None, None, None, None


def measure_modelspace_paths(
    file_path: str | Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_entities: int = DEFAULT_MAX_ENTITIES,
    spline_tolerance: float = DEFAULT_SPLINE_TOLERANCE,
    unit_override_code: int | None = None,
) -> DxfMeasurementReport:
    """Measure supported Modelspace paths without changing the source drawing."""
    if max_entities <= 0:
        raise ValueError("max_entities must be greater than zero")
    if spline_tolerance <= 0.0:
        raise ValueError("spline_tolerance must be greater than zero")

    path, _size, document = _load_document(file_path, max_file_bytes)
    source_unit = resolve_insunits(int(document.header.get("$INSUNITS", 0) or 0))
    unit = (
        resolve_insunits(unit_override_code)
        if unit_override_code is not None
        else source_unit
    )
    if unit_override_code is not None and not unit.is_resolved:
        raise ValueError("unit_override_code must identify a supported linear unit")

    measurements: list[DxfPathMeasurement] = []
    layer_totals: dict[str, float] = defaultdict(float)
    layer_counts: dict[str, int] = defaultdict(int)
    warnings: set[str] = set()
    total = 0.0
    measured_count = 0

    for index, entity in enumerate(document.modelspace()):
        if index >= max_entities:
            raise DxfImportError(
                f"DXF exceeds the configured Modelspace entity limit ({max_entities})"
            )
        kind = str(entity.dxftype()).upper()
        layer = str(entity.dxf.get("layer", "0"))
        handle_value = entity.dxf.get("handle")
        handle = str(handle_value) if handle_value is not None else None
        try:
            length, method, used_tolerance, warning = _measure_entity(
                entity, spline_tolerance
            )
        except (AttributeError, TypeError, ValueError, OverflowError) as exc:
            length, method, used_tolerance = None, None, None
            warning = f"Unable to measure {kind}: {exc}"

        length_mm = (
            length * unit.millimeters_per_unit
            if length is not None and unit.is_resolved
            else None
        )
        measurements.append(
            DxfPathMeasurement(
                source_index=index,
                handle=handle,
                entity_type=kind,
                layer=layer,
                length_drawing_units=length,
                length_mm=length_mm,
                method=method,
                tolerance_drawing_units=used_tolerance,
                warning=warning,
            )
        )
        if length is not None:
            total += length
            measured_count += 1
            layer_totals[layer] += length
            layer_counts[layer] += 1
        if warning:
            warnings.add(warning)

    by_layer = tuple(
        DxfLayerLength(
            layer=layer,
            path_count=layer_counts[layer],
            total_length_drawing_units=layer_totals[layer],
            total_length_mm=(
                layer_totals[layer] * unit.millimeters_per_unit
                if unit.is_resolved
                else None
            ),
        )
        for layer in sorted(layer_totals)
    )
    if not unit.is_resolved:
        warnings.add(
            "Drawing units are unresolved; lengths are in raw drawing units, "
            "not millimeters."
        )

    return DxfMeasurementReport(
        file_name=path.name,
        unit=unit,
        entity_count=len(measurements),
        measured_path_count=measured_count,
        total_length_drawing_units=total,
        total_length_mm=total * unit.millimeters_per_unit if unit.is_resolved else None,
        by_layer=by_layer,
        measurements=tuple(measurements),
        warnings=tuple(sorted(warnings)),
    )
