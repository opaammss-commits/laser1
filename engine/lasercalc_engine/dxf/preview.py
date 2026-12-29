"""Bounded, read-only 2D polyline payloads for the DXF preview.

Coordinates are returned in source drawing units. The module never writes to
or mutates the source document. Curves are flattened by ezdxf at a bounded
chord tolerance so the UI only needs to render finite XY points.
"""
from __future__ import annotations

from math import isfinite
from pathlib import Path
from typing import Any

from ezdxf.path import make_path

from lasercalc_engine.dxf.measure import (
    DEFAULT_MAX_BLOCK_DEPTH,
    DEFAULT_MAX_ENTITIES,
    _iter_modelspace_leaves,
)
from lasercalc_engine.dxf.metadata import (
    DEFAULT_MAX_FILE_BYTES,
    DxfImportError,
    _load_document,
    resolve_insunits,
)

DEFAULT_PREVIEW_TOLERANCE = 0.5
MAX_PREVIEW_PATHS = 10_000
MAX_PREVIEW_POINTS = 50_000
MAX_PREVIEW_TOLERANCE = 10.0
# Coordinates beyond this magnitude are not useful for a laser-bed preview and
# can overflow SVG viewBox arithmetic even when the source floats are finite.
MAX_PREVIEW_COORDINATE = 1_000_000_000_000.0


def build_dxf_preview(
    file_path: str | Path,
    *,
    unit_override_code: int | None = None,
    tolerance: float = DEFAULT_PREVIEW_TOLERANCE,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_entities: int = DEFAULT_MAX_ENTITIES,
    max_block_depth: int = DEFAULT_MAX_BLOCK_DEPTH,
    max_paths: int = MAX_PREVIEW_PATHS,
    max_points: int = MAX_PREVIEW_POINTS,
) -> dict[str, Any]:
    """Return bounded flattened XY paths and bounds for a read-only preview."""
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
        raise ValueError("Preview tolerance must be a finite positive number")
    tolerance = float(tolerance)
    if not isfinite(tolerance) or tolerance <= 0 or tolerance > MAX_PREVIEW_TOLERANCE:
        raise ValueError(f"Preview tolerance must be in (0, {MAX_PREVIEW_TOLERANCE}]")
    if isinstance(max_paths, bool) or not isinstance(max_paths, int) or not 1 <= max_paths <= MAX_PREVIEW_PATHS:
        raise ValueError(f"max_paths must be an integer in [1, {MAX_PREVIEW_PATHS}]")
    if isinstance(max_points, bool) or not isinstance(max_points, int) or not 2 <= max_points <= MAX_PREVIEW_POINTS:
        raise ValueError(f"max_points must be an integer in [2, {MAX_PREVIEW_POINTS}]")

    path, _size, document = _load_document(file_path, max_file_bytes)
    unit_code = unit_override_code
    unit = resolve_insunits(
        unit_code if unit_code is not None else int(document.header.get("$INSUNITS", 0) or 0)
    )
    if unit_override_code is not None and not unit.is_resolved:
        raise ValueError("unit_override_code must identify a supported linear unit")

    warnings: set[str] = set()
    paths: list[dict[str, Any]] = []
    point_count = 0
    min_x = min_y = float("inf")
    max_x = max_y = float("-inf")
    skipped_types: set[str] = set()
    truncated = False

    for entity, source_index, handle, layer, instance_path in _iter_modelspace_leaves(
        document,
        max_entities=max_entities,
        max_block_depth=max_block_depth,
        warnings=warnings,
    ):
        kind = str(entity.dxftype()).upper()
        try:
            flattened = make_path(entity).flattening(distance=tolerance)
            points: list[list[float]] = []
            previous: tuple[float, float] | None = None
            plane_z: float | None = None
            for vertex in flattened:
                x, y, z = float(vertex.x), float(vertex.y), float(vertex.z)
                if not all(isfinite(value) for value in (x, y, z)):
                    raise ValueError("non-finite coordinate")
                if abs(x) > MAX_PREVIEW_COORDINATE or abs(y) > MAX_PREVIEW_COORDINATE:
                    raise ValueError(
                        f"coordinate exceeds the preview safety limit ({MAX_PREVIEW_COORDINATE:g})"
                    )
                if plane_z is None:
                    plane_z = z
                elif abs(z - plane_z) > max(1e-8, tolerance * 1e-6):
                    raise ValueError("non-planar geometry is not supported by the 2D preview")
                current = (x, y)
                if current != previous:
                    if point_count + len(points) >= max_points:
                        truncated = True
                        break
                    points.append([x, y])
                    previous = current
            if truncated:
                warnings.add(f"Preview point limit ({max_points}) reached; remaining geometry was omitted.")
                break
            if len(points) < 2:
                if points:
                    skipped_types.add(kind)
                continue
            if len(paths) >= max_paths:
                truncated = True
                warnings.add(f"Preview path limit ({max_paths}) reached; remaining geometry was omitted.")
                break
            for x, y in points:
                min_x, min_y = min(min_x, x), min(min_y, y)
                max_x, max_y = max(max_x, x), max(max_y, y)
            point_count += len(points)
            paths.append({
                "source_index": source_index,
                "handle": handle,
                "entity_type": kind,
                "layer": layer,
                "instance_path": list(instance_path),
                "closed": bool(make_path(entity).is_closed),
                "points": points,
            })
        except (AttributeError, TypeError, ValueError, OverflowError) as exc:
            skipped_types.add(kind)
            warnings.add(f"Preview skipped {kind} on layer {layer}: {exc}")

    if skipped_types:
        warnings.add("Some entity types or non-planar paths could not be previewed: " + ", ".join(sorted(skipped_types)))
    bounds = None if not paths else {
        "min_x": min_x, "min_y": min_y, "max_x": max_x, "max_y": max_y,
    }
    return {
        "preview_version": "dxf-preview-v1",
        "file_name": path.name,
        "unit": {
            "code": unit.code,
            "name": unit.name,
            "millimeters_per_unit": unit.millimeters_per_unit,
            "is_resolved": unit.is_resolved,
        },
        "coordinate_space": "WCS_XY",
        "tolerance_drawing_units": tolerance,
        "path_count": len(paths),
        "point_count": point_count,
        "truncated": truncated,
        "bounds": bounds,
        "paths": paths,
        "warnings": sorted(warnings),
    }
