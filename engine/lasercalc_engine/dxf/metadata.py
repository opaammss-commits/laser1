"""Safe DXF document inspection and unit metadata resolution.

This module intentionally does not classify machining operations or modify geometry.
It reads document metadata and layer declarations only.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path
from typing import Any


DEFAULT_MAX_FILE_BYTES = 100 * 1024 * 1024

# DXF $INSUNITS values mapped to millimeters per drawing unit.
# Values follow the AutoCAD INSUNITS enumeration.
_UNIT_FACTORS_TO_MM: dict[int, tuple[str, float]] = {
    1: ("in", 25.4),
    2: ("ft", 304.8),
    3: ("mi", 1_609_344.0),
    4: ("mm", 1.0),
    5: ("cm", 10.0),
    6: ("m", 1_000.0),
    7: ("km", 1_000_000.0),
    8: ("microin", 0.0000254),
    9: ("mil", 0.0254),
    10: ("yd", 914.4),
    11: ("angstrom", 1e-7),
    12: ("nm", 1e-6),
    13: ("micron", 0.001),
    14: ("dm", 100.0),
    15: ("dam", 10_000.0),
    16: ("hm", 100_000.0),
    17: ("Gm", 1e12),
    18: ("AU", 149_597_870_700_000.0),
    19: ("ly", 9.4607304725808e18),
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
    """Resolved drawing-unit metadata."""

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
    """Serializable metadata returned by the DXF inspection stage."""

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
    if code == 0:
        return DxfUnit(code=0, name=None, millimeters_per_unit=None, is_resolved=False)
    resolved = _UNIT_FACTORS_TO_MM.get(code)
    if resolved is None:
        return DxfUnit(code=code, name=None, millimeters_per_unit=None, is_resolved=False)
    name, factor = resolved
    return DxfUnit(code=code, name=name, millimeters_per_unit=factor, is_resolved=True)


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
        # Many DXF writers leave the default +/-1e20 sentinel values when
        # extents have not been calculated.
        return None, None
    return minimum, maximum


def inspect_dxf(
    file_path: str | Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> DxfDocumentMetadata:
    """Read a DXF and return document metadata without changing the source file.

    Unitless/unknown documents remain unresolved. Callers must request an explicit
    unit choice before converting drawing coordinates to physical dimensions.
    """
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
    if max_file_bytes <= 0:
        raise ValueError("max_file_bytes must be greater than zero")
    if size > max_file_bytes:
        raise DxfImportError(
            f"DXF file exceeds the configured size limit ({max_file_bytes} bytes)"
        )

    try:
        import ezdxf
        from ezdxf import DXFError
    except ImportError as exc:
        raise DxfImportError(
            "DXF support is not installed; install the engine geometry extra"
        ) from exc

    try:
        document = ezdxf.readfile(path)
        modelspace = document.modelspace()
        layers = tuple(
            DxfLayerMetadata(
                name=str(layer.dxf.name),
                color=int(layer.dxf.color),
                is_off=bool(layer.is_off()),
                is_frozen=bool(layer.is_frozen()),
                is_locked=bool(layer.is_locked()),
            )
            for layer in document.layers
        )
        unit_code = int(document.header.get("$INSUNITS", 0) or 0)
        extmin = _vec3_tuple(document.header.get("$EXTMIN"))
        extmax = _vec3_tuple(document.header.get("$EXTMAX"))
        extmin, extmax = _valid_extents(extmin, extmax)
        warnings: list[str] = []
        unit = resolve_insunits(unit_code)
        if not unit.is_resolved:
            warnings.append(
                "Drawing units are unitless or unsupported; physical dimensions "
                "require an explicit user-selected unit."
            )
        return DxfDocumentMetadata(
            file_name=path.name,
            file_size_bytes=size,
            dxf_version=str(document.dxfversion),
            unit=unit,
            layer_count=len(layers),
            layers=layers,
            modelspace_entity_count=sum(1 for _ in modelspace),
            extents_min=extmin,
            extents_max=extmax,
            warnings=tuple(warnings),
        )
    except DxfImportError:
        raise
    except (OSError, DXFError, ValueError, TypeError) as exc:
        raise DxfImportError(f"Unable to read DXF document: {exc}") from exc
