"""Safe DXF document inspection and unit metadata resolution."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path
from typing import Any

DEFAULT_MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_FILE_BYTES_LIMIT = 100 * 1024 * 1024
DEFAULT_MAX_MODELSPACE_ENTITIES = 250_000
MAX_MODELSPACE_ENTITIES_LIMIT = 1_000_000
MAX_LAYER_COUNT_LIMIT = 10_000

# AutoCAD INSUNITS values mapped to millimeters per drawing unit.
_UNIT_FACTORS_TO_MM: dict[int, tuple[str, float]] = {
    1: ("in", 25.4), 2: ("ft", 304.8), 3: ("mi", 1_609_344.0),
    4: ("mm", 1.0), 5: ("cm", 10.0), 6: ("m", 1_000.0),
    7: ("km", 1_000_000.0), 8: ("microin", 0.0000254),
    9: ("mil", 0.0254), 10: ("yd", 914.4), 11: ("angstrom", 1e-7),
    12: ("nm", 1e-6), 13: ("micron", 0.001), 14: ("dm", 100.0),
    15: ("dam", 10_000.0), 16: ("hm", 100_000.0), 17: ("Gm", 1e12),
    18: ("AU", 149_597_870_700_000.0), 19: ("ly", 9.4607304725808e18),
    20: ("pc", 3.085677581491367e19),
    21: ("US survey ft", 1200.0 / 3.937),
    22: ("US survey in", 100.0 / 3.937),
    23: ("US survey yd", 3600.0 / 3.937),
    24: ("US survey mi", 6336000.0 / 3.937),
}


class DxfImportError(ValueError):
    """A DXF file cannot be safely inspected."""


@dataclass(frozen=True)
class DxfUnit:
    code: int
    name: str | None
    millimeters_per_unit: float | None
    is_resolved: bool


@dataclass(frozen=True)
class DxfLayerMetadata:
    """Layer declaration; operation meaning is intentionally not inferred."""
    name: str
    color: int
    is_off: bool
    is_frozen: bool
    is_locked: bool


@dataclass(frozen=True)
class DxfDocumentMetadata:
    file_name: str
    file_size_bytes: int
    dxf_version: str
    unit: DxfUnit
    layer_count: int
    layers: tuple[DxfLayerMetadata, ...]
    modelspace_entity_count: int
    extents_min: tuple[float, float, float] | None
    extents_max: tuple[float, float, float] | None
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_insunits(code: int) -> DxfUnit:
    """Resolve an INSUNITS code without guessing for unitless/unknown values."""
    if isinstance(code, bool) or not isinstance(code, int):
        raise ValueError("INSUNITS code must be an integer")
    if code == 0:
        return DxfUnit(0, None, None, False)
    resolved = _UNIT_FACTORS_TO_MM.get(code)
    if resolved is None:
        return DxfUnit(code, None, None, False)
    name, factor = resolved
    return DxfUnit(code, name, factor, True)


def _validated_path(
    file_path: str | Path,
    max_file_bytes: int,
) -> tuple[Path, int]:
    path = Path(file_path).expanduser()
    if path.suffix.lower() != ".dxf":
        raise DxfImportError("Unsupported file extension; expected .dxf")
    if not path.exists():
        raise DxfImportError("DXF file does not exist")
    if not path.is_file():
        raise DxfImportError("DXF path is not a regular file")
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise DxfImportError(f"Unable to inspect DXF file: {exc}") from exc
    if size <= 0:
        raise DxfImportError("DXF file is empty")
    if isinstance(max_file_bytes, bool) or not isinstance(max_file_bytes, int):
        raise ValueError("max_file_bytes must be an integer")
    if max_file_bytes <= 0:
        raise ValueError("max_file_bytes must be greater than zero")
    if max_file_bytes > MAX_FILE_BYTES_LIMIT:
        raise ValueError(
            f"max_file_bytes cannot exceed the safety limit ({MAX_FILE_BYTES_LIMIT})"
        )
    if size > max_file_bytes:
        raise DxfImportError(
            f"DXF file exceeds the configured size limit ({max_file_bytes} bytes)"
        )
    return path, size


def _load_document(
    file_path: str | Path,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
):
    """Validate once and parse once; shared by metadata and entity stages."""
    path, size = _validated_path(file_path, max_file_bytes)
    try:
        import ezdxf
    except ImportError as exc:
        raise DxfImportError(
            "DXF support is not installed; install the engine geometry extra"
        ) from exc
    try:
        return path, size, ezdxf.readfile(path)
    except MemoryError:
        raise
    except Exception as exc:
        # Parser internals can raise unexpected ordinary exceptions on damaged files.
        # Memory exhaustion must propagate rather than being disguised as a bad file.
        raise DxfImportError(f"Unable to read DXF document: {exc}") from exc


def _vec3_tuple(value: Any) -> tuple[float, float, float] | None:
    if value is None:
        return None
    try:
        coords = tuple(float(part) for part in value)
    except (TypeError, ValueError):
        return None
    if len(coords) < 3:
        coords = (*coords, *(0.0 for _ in range(3 - len(coords))))
    result = coords[0], coords[1], coords[2]
    return result if all(isfinite(part) for part in result) else None


def _valid_extents(
    minimum: tuple[float, float, float] | None,
    maximum: tuple[float, float, float] | None,
) -> tuple[
    tuple[float, float, float] | None,
    tuple[float, float, float] | None,
]:
    if minimum is None or maximum is None:
        return None, None
    if any(low > high for low, high in zip(minimum, maximum)):
        # Uncalculated DXF extents commonly use +/-1e20 sentinel values.
        return None, None
    return minimum, maximum


def inspect_dxf(
    file_path: str | Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_entities: int = DEFAULT_MAX_MODELSPACE_ENTITIES,
) -> DxfDocumentMetadata:
    """Read document metadata without modifying the source file."""
    if isinstance(max_entities, bool) or not isinstance(max_entities, int):
        raise ValueError("max_entities must be an integer")
    if max_entities <= 0:
        raise ValueError("max_entities must be greater than zero")
    if max_entities > MAX_MODELSPACE_ENTITIES_LIMIT:
        raise ValueError(
            "max_entities cannot exceed the safety limit "
            f"({MAX_MODELSPACE_ENTITIES_LIMIT})"
        )
    path, size, document = _load_document(file_path, max_file_bytes)
    modelspace = document.modelspace()
    layer_records: list[DxfLayerMetadata] = []
    for index, layer in enumerate(document.layers):
        if index >= MAX_LAYER_COUNT_LIMIT:
            raise DxfImportError(
                f"DXF exceeds the layer count safety limit ({MAX_LAYER_COUNT_LIMIT})"
            )
        layer_records.append(
            DxfLayerMetadata(
                name=str(layer.dxf.name),
                color=int(layer.dxf.color),
                is_off=bool(layer.is_off()),
                is_frozen=bool(layer.is_frozen()),
                is_locked=bool(layer.is_locked()),
            )
        )
    layers = tuple(layer_records)
    modelspace_entity_count = 0
    for _entity in modelspace:
        modelspace_entity_count += 1
        if modelspace_entity_count > max_entities:
            raise DxfImportError(
                f"DXF exceeds the configured Modelspace entity limit ({max_entities})"
            )
    unit = resolve_insunits(int(document.header.get("$INSUNITS", 0) or 0))
    extmin = _vec3_tuple(document.header.get("$EXTMIN"))
    extmax = _vec3_tuple(document.header.get("$EXTMAX"))
    extmin, extmax = _valid_extents(extmin, extmax)
    warnings = ()
    if not unit.is_resolved:
        warnings = (
            "Drawing units are unitless or unsupported; physical dimensions "
            "require an explicit user-selected unit.",
        )
    return DxfDocumentMetadata(
        file_name=path.name,
        file_size_bytes=size,
        dxf_version=str(document.dxfversion),
        unit=unit,
        layer_count=len(layers),
        layers=layers,
        modelspace_entity_count=modelspace_entity_count,
        extents_min=extmin,
        extents_max=extmax,
        warnings=warnings,
    )
