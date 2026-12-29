"""Explicit layer-to-operation mapping for analyzed DXF paths.

No operation is inferred from layer names, colors, or CAD conventions.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Mapping

from lasercalc_engine.dxf.measure import DxfMeasurementReport


class OperationType(str, Enum):
    CUT = "cut"
    VECTOR_ENGRAVE = "vector_engrave"
    SCORE = "score"
    IGNORE = "ignore"


@dataclass(frozen=True)
class DxfClassifiedPath:
    source_index: int
    handle: str | None
    entity_type: str
    layer: str
    operation: str | None
    length_drawing_units: float | None
    length_mm: float | None
    instance_path: tuple[str, ...]
    warning: str | None


@dataclass(frozen=True)
class DxfOperationLength:
    operation: str
    path_count: int
    total_length_drawing_units: float
    total_length_mm: float | None


@dataclass(frozen=True)
class DxfOperationReport:
    file_name: str
    layer_mapping: tuple[tuple[str, str], ...]
    assigned_layers: tuple[str, ...]
    unassigned_layers: tuple[str, ...]
    paths: tuple[DxfClassifiedPath, ...]
    by_operation: tuple[DxfOperationLength, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify_layer_operations(
    measurement: DxfMeasurementReport,
    layer_mapping: Mapping[str, str | OperationType],
) -> DxfOperationReport:
    """Apply exact, user-provided layer mappings to measured DXF entities."""
    normalized: dict[str, str] = {}
    for layer, operation in layer_mapping.items():
        if not isinstance(layer, str) or not layer:
            raise ValueError("Layer mapping keys must be non-empty strings")
        try:
            normalized[layer] = OperationType(operation).value
        except (TypeError, ValueError) as exc:
            allowed = ", ".join(item.value for item in OperationType)
            raise ValueError(
                f"Invalid operation for layer {layer!r}; expected one of: {allowed}"
            ) from exc

    present_layers = {path.layer for path in measurement.measurements}
    stale_layers = sorted(set(normalized) - present_layers)
    unassigned_layers = sorted(present_layers - set(normalized))
    assigned_layers = sorted(present_layers & set(normalized))

    paths: list[DxfClassifiedPath] = []
    totals: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    for path in measurement.measurements:
        operation = normalized.get(path.layer)
        paths.append(
            DxfClassifiedPath(
                source_index=path.source_index,
                handle=path.handle,
                entity_type=path.entity_type,
                layer=path.layer,
                operation=operation,
                length_drawing_units=path.length_drawing_units,
                length_mm=path.length_mm,
                instance_path=path.instance_path,
                warning=path.warning,
            )
        )
        if (
            operation is not None
            and operation != OperationType.IGNORE.value
            and path.length_drawing_units is not None
        ):
            totals[operation] += path.length_drawing_units
            counts[operation] += 1

    by_operation = tuple(
        DxfOperationLength(
            operation=operation,
            path_count=counts[operation],
            total_length_drawing_units=totals[operation],
            total_length_mm=(
                totals[operation] * measurement.unit.millimeters_per_unit
                if measurement.unit.is_resolved
                else None
            ),
        )
        for operation in sorted(totals)
    )

    warnings = list(measurement.warnings)
    if unassigned_layers:
        warnings.append(
            "Unassigned layers require explicit operation mapping: "
            + ", ".join(unassigned_layers)
        )
    if stale_layers:
        warnings.append(
            "Layer mappings do not match entities in this DXF: "
            + ", ".join(stale_layers)
        )

    return DxfOperationReport(
        file_name=measurement.file_name,
        layer_mapping=tuple(sorted(normalized.items())),
        assigned_layers=tuple(assigned_layers),
        unassigned_layers=tuple(unassigned_layers),
        paths=tuple(paths),
        by_operation=by_operation,
        warnings=tuple(sorted(set(warnings))),
    )
