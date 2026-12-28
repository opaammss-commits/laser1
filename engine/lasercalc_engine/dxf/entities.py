"""Normalized, read-only inventory of top-level Modelspace DXF entities.

Block references are recorded as INSERT entities but are not expanded here.
Their transformed child traversal belongs to the next implementation stage.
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


@dataclass(frozen=True)
class DxfEntityRecord:
    """Stable source identity for one top-level Modelspace entity."""

    source_index: int
    handle: str | None
    entity_type: str
    layer: str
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


def inspect_modelspace_entities(
    file_path: str | Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_entities: int = DEFAULT_MAX_ENTITIES,
) -> DxfEntityInventory:
    """Inventory Modelspace entities without expanding blocks or changing DXF."""
    if max_entities <= 0:
        raise ValueError("max_entities must be greater than zero")

    path, _size, document = _load_document(file_path, max_file_bytes)
    type_counts: Counter[str] = Counter()
    layer_counts: Counter[str] = Counter()
    records: list[DxfEntityRecord] = []
    insert_count = 0

    for index, entity in enumerate(document.modelspace()):
        if index >= max_entities:
            raise DxfImportError(
                f"DXF exceeds the configured Modelspace entity limit ({max_entities})"
            )
        entity_type = str(entity.dxftype()).upper()
        layer = str(entity.dxf.get("layer", "0"))
        handle_value = entity.dxf.get("handle")
        handle = str(handle_value) if handle_value is not None else None
        records.append(
            DxfEntityRecord(
                source_index=index,
                handle=handle,
                entity_type=entity_type,
                layer=layer,
            )
        )
        type_counts[entity_type] += 1
        layer_counts[layer] += 1
        if entity_type == "INSERT":
            insert_count += 1

    warnings: list[str] = []
    if insert_count:
        warnings.append(
            f"{insert_count} block reference(s) were recorded but not expanded; "
            "block traversal is handled by a later analysis stage."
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
