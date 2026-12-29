"""Normalized, read-only inventory of Modelspace DXF entities.

Coordinates remain in their source drawing units and declared DXF coordinate
system. Block references are recorded, not expanded, in this stage.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from lasercalc_engine.dxf.metadata import (
    DEFAULT_MAX_FILE_BYTES,
    DxfImportError,
    _load_document,
)

DEFAULT_MAX_ENTITIES = 250_000
MAX_ENTITIES_LIMIT = 1_000_000


@dataclass(frozen=True)
class DxfEntityRecord:
    """Source identity and primitive geometry for one Modelspace entity."""

    source_index: int
    handle: str | None
    entity_type: str
    layer: str
    coordinate_system: str | None
    geometry: dict[str, Any] | None
    layout: str = "Modelspace"


@dataclass(frozen=True)
class DxfEntityInventory:
    """Deterministic entity and layer counts without inferred operations."""

    file_name: str
    modelspace_entity_count: int
    insert_count: int
    entity_type_counts: tuple[tuple[str, int], ...]
    layer_entity_counts: tuple[tuple[str, int], ...]
    records: tuple[DxfEntityRecord, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _point3(value: Any) -> tuple[float, float, float]:
    coords = tuple(float(part) for part in value)
    if len(coords) < 3:
        coords = (*coords, *(0.0 for _ in range(3 - len(coords))))
    return coords[0], coords[1], coords[2]


def _points3(values: Any) -> tuple[tuple[float, float, float], ...]:
    return tuple(_point3(value) for value in values)


def _entity_geometry(entity: Any) -> tuple[str | None, dict[str, Any] | None]:
    """Convert supported entity attributes to plain Python values; never mutate."""
    kind = str(entity.dxftype()).upper()
    dxf = entity.dxf

    if kind == "LINE":
        return "WCS", {"start": _point3(dxf.start), "end": _point3(dxf.end)}

    if kind in {"CIRCLE", "ARC"}:
        geometry: dict[str, Any] = {
            "center_ocs": _point3(dxf.center),
            "radius": float(dxf.radius),
            "extrusion": _point3(dxf.get("extrusion", (0, 0, 1))),
        }
        if kind == "ARC":
            geometry["start_angle_degrees"] = float(dxf.start_angle)
            geometry["end_angle_degrees"] = float(dxf.end_angle)
        return "OCS", geometry

    if kind == "LWPOLYLINE":
        return "OCS", {
            "vertices_xy_bulge": tuple(
                (float(x), float(y), float(bulge))
                for x, y, bulge in entity.get_points("xyb")
            ),
            "elevation": _point3(dxf.get("elevation", (0.0, 0.0, 0.0))),
            "closed": bool(entity.closed),
            "extrusion": _point3(dxf.get("extrusion", (0, 0, 1))),
        }

    if kind == "POLYLINE" and entity.get_mode() == "AcDb2dPolyline":
        return "OCS", {
            "vertices_xy_bulge": tuple(
                (
                    float(vertex.dxf.location.x),
                    float(vertex.dxf.location.y),
                    float(vertex.dxf.get("bulge", 0.0)),
                )
                for vertex in entity.vertices
            ),
            "closed": bool(entity.is_closed),
            "elevation": float(dxf.get("elevation", 0.0)),
            "extrusion": _point3(dxf.get("extrusion", (0, 0, 1))),
        }

    if kind == "ELLIPSE":
        return "WCS", {
            "center": _point3(dxf.center),
            "major_axis": _point3(dxf.major_axis),
            "ratio": float(dxf.ratio),
            "start_parameter": float(dxf.get("start_param", 0.0)),
            "end_parameter": float(dxf.get("end_param", 6.283185307179586)),
            "extrusion": _point3(dxf.get("extrusion", (0, 0, 1))),
        }

    if kind == "SPLINE":
        return "WCS", {
            "degree": int(dxf.degree),
            "flags": int(dxf.get("flags", 0)),
            "control_points": _points3(entity.control_points),
            "fit_points": _points3(entity.fit_points),
            "knots": tuple(float(value) for value in entity.knots),
            "weights": tuple(float(value) for value in entity.weights),
        }

    if kind == "POINT":
        return "WCS", {"location": _point3(dxf.location)}

    if kind == "INSERT":
        return "OCS", {
            "block_name": str(dxf.name),
            "insert_ocs": _point3(dxf.insert),
            "x_scale": float(dxf.get("xscale", 1.0)),
            "y_scale": float(dxf.get("yscale", 1.0)),
            "z_scale": float(dxf.get("zscale", 1.0)),
            "rotation_degrees": float(dxf.get("rotation", 0.0)),
            "row_count": int(dxf.get("row_count", 1)),
            "column_count": int(dxf.get("column_count", 1)),
            "row_spacing": float(dxf.get("row_spacing", 0.0)),
            "column_spacing": float(dxf.get("column_spacing", 0.0)),
            "extrusion": _point3(dxf.get("extrusion", (0, 0, 1))),
        }

    return None, None


def inspect_modelspace_entities(
    file_path: str | Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_entities: int = DEFAULT_MAX_ENTITIES,
) -> DxfEntityInventory:
    """Inventory Modelspace entities without expanding blocks or changing DXF."""
    if isinstance(max_entities, bool) or not isinstance(max_entities, int):
        raise ValueError("max_entities must be an integer")
    if max_entities <= 0:
        raise ValueError("max_entities must be greater than zero")
    if max_entities > MAX_ENTITIES_LIMIT:
        raise ValueError(
            f"max_entities cannot exceed the safety limit ({MAX_ENTITIES_LIMIT})"
        )

    path, _size, document = _load_document(file_path, max_file_bytes)
    type_counts: Counter[str] = Counter()
    layer_counts: Counter[str] = Counter()
    records: list[DxfEntityRecord] = []
    insert_count = 0
    unsupported_types: set[str] = set()

    for index, entity in enumerate(document.modelspace()):
        if index >= max_entities:
            raise DxfImportError(
                f"DXF exceeds the configured Modelspace entity limit ({max_entities})"
            )
        entity_type = str(entity.dxftype()).upper()
        layer = str(entity.dxf.get("layer", "0"))
        handle_value = entity.dxf.get("handle")
        handle = str(handle_value) if handle_value is not None else None
        coordinate_system, geometry = _entity_geometry(entity)
        records.append(
            DxfEntityRecord(
                source_index=index,
                handle=handle,
                entity_type=entity_type,
                layer=layer,
                coordinate_system=coordinate_system,
                geometry=geometry,
            )
        )
        type_counts[entity_type] += 1
        layer_counts[layer] += 1
        if entity_type == "INSERT":
            insert_count += 1
        if geometry is None:
            unsupported_types.add(entity_type)

    warnings: list[str] = []
    if insert_count:
        warnings.append(
            f"{insert_count} block reference(s) were recorded but not expanded; "
            "block traversal is handled by a later analysis stage."
        )
    if unsupported_types:
        names = ", ".join(sorted(unsupported_types))
        warnings.append(
            f"Geometry extraction is not implemented for entity type(s): {names}."
        )

    return DxfEntityInventory(
        file_name=path.name,
        modelspace_entity_count=len(records),
        insert_count=insert_count,
        entity_type_counts=tuple(sorted(type_counts.items())),
        layer_entity_counts=tuple(sorted(layer_counts.items())),
        records=tuple(records),
        warnings=tuple(warnings),
    )
