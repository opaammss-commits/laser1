"""Bounded DXF-to-normalized-geometry intake for the V3 nesting core.

This adapter expands supported block instances using the existing DXF traversal
pipeline and retains source provenance. Unsupported entities remain explicit
blocking diagnostics; this module never treats a partial import as nestable.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from lasercalc_engine.dxf.measure import (
    DEFAULT_MAX_BLOCK_DEPTH,
    DEFAULT_MAX_ENTITIES,
    MAX_BLOCK_DEPTH_LIMIT,
    MAX_ENTITIES_LIMIT,
    _iter_modelspace_leaves,
)
from lasercalc_engine.dxf.metadata import (
    DEFAULT_MAX_FILE_BYTES,
    DxfImportError,
    _load_document,
    resolve_insunits,
)
from lasercalc_engine.nesting.geometry import (
    GeometryNormalizationError,
    NormalizedPath,
    normalize_dxf_entity,
)


@dataclass(frozen=True, slots=True)
class ImportedGeometryPath:
    path: NormalizedPath
    source_index: int
    source_handle: str | None
    layer: str
    instance_path: tuple[str, ...]
    color_index: int | None = None
    true_color: int | None = None
    source_file_name: str | None = None


@dataclass(frozen=True, slots=True)
class RejectedGeometryEntity:
    source_index: int
    source_handle: str | None
    entity_type: str
    layer: str
    instance_path: tuple[str, ...]
    reason: str


@dataclass(frozen=True, slots=True)
class DxfGeometryImportReport:
    file_name: str
    unit_code: int
    unit_name: str
    millimeters_per_unit: float
    tolerance_mm: float
    source_entity_count: int
    expanded_entity_count: int
    paths: tuple[ImportedGeometryPath, ...]
    rejected_entities: tuple[RejectedGeometryEntity, ...]
    warnings: tuple[str, ...]
    ready_for_nesting: bool


def import_dxf_geometry(
    file_path: str | Path,
    *,
    tolerance_mm: float,
    unit_override_code: int | None = None,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_entities: int = DEFAULT_MAX_ENTITIES,
    max_block_depth: int = DEFAULT_MAX_BLOCK_DEPTH,
) -> DxfGeometryImportReport:
    """Read and normalize all Modelspace leaf entities without mutating the DXF.

    Unitless/unknown drawings require an explicit supported override. Any
    unsupported or invalid entity is returned as a blocking diagnostic, so a
    caller cannot mistake a partial geometry import for a complete job.
    """
    if unit_override_code is not None and (
        isinstance(unit_override_code, bool) or not isinstance(unit_override_code, int)
    ):
        raise ValueError("unit_override_code must be an integer when provided")
    if isinstance(tolerance_mm, bool) or not isinstance(tolerance_mm, (int, float)):
        raise ValueError("tolerance_mm must be a finite positive number")
    tolerance_mm = float(tolerance_mm)
    if not isfinite(tolerance_mm) or tolerance_mm <= 0.0:
        raise ValueError("tolerance_mm must be a finite positive number")
    if isinstance(max_entities, bool) or not isinstance(max_entities, int):
        raise ValueError("max_entities must be an integer")
    if not 1 <= max_entities <= MAX_ENTITIES_LIMIT:
        raise ValueError(f"max_entities must be in [1, {MAX_ENTITIES_LIMIT}]")
    if isinstance(max_block_depth, bool) or not isinstance(max_block_depth, int):
        raise ValueError("max_block_depth must be an integer")
    if not 1 <= max_block_depth <= MAX_BLOCK_DEPTH_LIMIT:
        raise ValueError(f"max_block_depth must be in [1, {MAX_BLOCK_DEPTH_LIMIT}]")

    path, _size, document = _load_document(file_path, max_file_bytes)
    unit_code = (
        unit_override_code
        if unit_override_code is not None
        else int(document.header.get("$INSUNITS", 0) or 0)
    )
    unit = resolve_insunits(unit_code)
    if not unit.is_resolved or unit.millimeters_per_unit is None or unit.name is None:
        raise DxfImportError(
            "DXF units are unresolved; choose an explicit supported unit override before nesting"
        )

    warnings: set[str] = set()
    normalized: list[ImportedGeometryPath] = []
    rejected: list[RejectedGeometryEntity] = []
    expanded_count = 0

    for entity, source_index, source_handle, layer, instance_path in _iter_modelspace_leaves(
        document,
        max_entities=max_entities,
        max_block_depth=max_block_depth,
        warnings=warnings,
    ):
        expanded_count += 1
        entity_type = str(entity.dxftype()).upper()
        try:
            result = normalize_dxf_entity(
                entity,
                millimeters_per_unit=unit.millimeters_per_unit,
                tolerance_mm=tolerance_mm,
            )
            raw_color = entity.dxf.get("color")
            try:
                source_layer = document.layers.get(layer)
            except Exception:
                source_layer = None
            layer_color = None
            layer_true_color = None
            if source_layer is not None:
                try:
                    layer_color = int(source_layer.dxf.color)
                except Exception:
                    pass
                try:
                    layer_true_color = int(source_layer.dxf.true_color)
                except Exception:
                    pass
            is_by_layer = raw_color in (None, 256)
            effective_color = (
                int(raw_color)
                if raw_color not in (None, 0, 256)
                else (int(layer_color) if is_by_layer and layer_color is not None else None)
            )
            raw_true_color = entity.dxf.get("true_color")
            effective_true_color = (
                int(raw_true_color)
                if raw_true_color is not None
                else (int(layer_true_color) if is_by_layer and layer_true_color is not None else None)
            )
            normalized.append(
                ImportedGeometryPath(
                    path=result,
                    source_index=source_index,
                    source_handle=source_handle,
                    layer=layer,
                    instance_path=instance_path,
                    color_index=effective_color,
                    true_color=effective_true_color,
                    source_file_name=path.name,
                )
            )
        except (GeometryNormalizationError, AttributeError, TypeError, ValueError) as exc:
            rejected.append(
                RejectedGeometryEntity(
                    source_index=source_index,
                    source_handle=source_handle,
                    entity_type=entity_type,
                    layer=layer,
                    instance_path=instance_path,
                    reason=str(exc),
                )
            )

    source_count = len(document.modelspace())
    diagnostics = tuple(sorted(warnings))
    rejected_items = tuple(rejected)
    ready = bool(normalized) and not rejected_items and not diagnostics
    return DxfGeometryImportReport(
        file_name=path.name,
        unit_code=unit.code,
        unit_name=unit.name,
        millimeters_per_unit=unit.millimeters_per_unit,
        tolerance_mm=float(tolerance_mm),
        source_entity_count=source_count,
        expanded_entity_count=expanded_count,
        paths=tuple(normalized),
        rejected_entities=rejected_items,
        warnings=diagnostics,
        ready_for_nesting=ready,
    )
